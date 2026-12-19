"""평가(A→B·C·D 병렬→E)와 대화(F) 실행, 서버 검증, 저장."""
import asyncio

from jsonschema import ValidationError

from .. import contracts
from ..agents import roles
from ..context import AppContext
from ..errors import ApiError, invalid, model_failed, not_found, stale
from ..seed import STUDENT_TEAM_ID
from . import replay

# 대화 에이전트에 넘기는 최근 메시지 수(학생·거부기 6번 주고받은 만큼).
HISTORY_LIMIT = 12


def _student_team(ctx: AppContext, team_id: int) -> dict:
    team = ctx.db.get_team(team_id)
    if team is None:
        raise not_found("없는 모둠입니다.")
    if team_id != STUDENT_TEAM_ID:
        raise invalid("학생용 경로는 A모둠만 사용할 수 있습니다.")
    return team


def _check_result(result: dict, outline: dict) -> None:
    """공개할 평가 결과의 형식, 원문 경로, 피드백 ID 중복을 확인한다."""
    try:
        contracts.check("Result", result)
    except ValidationError as e:
        raise model_failed("평가 결과가 계약과 다릅니다: " + contracts.describe(e))
    ids = [f["feedback_id"] for f in result["feedback"]]
    if len(set(ids)) != len(ids):
        raise model_failed("피드백 ID가 중복됩니다.")
    for f in result["feedback"]:
        if not contracts.path_exists(outline, f["path"]):
            raise model_failed("피드백 path가 개요에 없습니다.")


async def _gather(*coros):
    """하나라도 실패하면 나머지를 취소하고 예외를 올린다."""
    tasks = [asyncio.ensure_future(c) for c in coros]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


async def _pipeline(ctx: AppContext, team: dict, outline: dict):
    """live 평가. 정상 기준 LLM 5회(A, B, C, D, E)."""
    case = {"team": team, "outline": outline}
    parsed = await roles.run_a(ctx.llm, case)

    async def verify():
        hits = await ctx.search.hits_for(team, outline)
        return await roles.run_c(ctx.llm, case, parsed, hits), hits

    logic, (verification, hits), perspective = await _gather(
        roles.run_b(ctx.llm, case, parsed), verify(), roles.run_d(ctx.llm, case, parsed)
    )
    verdicts = {}
    result = await roles.run_e(ctx.llm, case, parsed, logic, verification, perspective, verdicts)
    analysis = {"A": parsed, "B": logic, "C": verification, "D": perspective, "hits": hits, "verdicts": verdicts}
    return result, analysis


def _commit_allowed(ctx: AppContext, generation: int) -> None:
    if generation != ctx.generation:
        raise stale("초기화 전에 시작된 요청이라 저장하지 않았습니다.")


async def evaluate(ctx: AppContext, request: dict) -> dict:
    team = _student_team(ctx, request["team_id"])
    outline = request["outline"]
    unknown = {i for ev in outline["evidence"] for i in ev["source_ids"]} - contracts.source_ids_of(team)
    if unknown:
        raise invalid("모둠 조사 자료에 없는 source_id: " + ", ".join(sorted(unknown)))

    generation, mode = ctx.generation, ctx.run_mode
    async with ctx.team_lock(team["team_id"]):
        if mode == "replay":
            result, verdicts = replay.evaluate(request)
            analysis = {"replay": True, "verdicts": verdicts}
        else:
            result, analysis = await _pipeline(ctx, team, outline)
        _check_result(result, outline)
        _commit_allowed(ctx, generation)
        evaluation_id, outline_id = ctx.db.save_evaluation(team["team_id"], outline, mode, result, analysis)
    return {"evaluation_id": evaluation_id, "outline_id": outline_id, "origin": mode, "result": result}


def _lesson3_context(ctx: AppContext, request: dict):
    team_id = request["team_id"]
    owner, evaluation = ctx.db.get_evaluation(request["evaluation_id"])
    if evaluation is None:
        raise not_found("없는 평가입니다.")
    if owner != team_id:
        raise invalid("다른 모둠의 평가는 참조할 수 없습니다.")
    if ctx.db.latest_evaluation(team_id)["evaluation_id"] != evaluation["evaluation_id"]:
        raise stale("이전 평가입니다. 최신 평가를 다시 불러오세요.")
    focus = next((f for f in evaluation["result"]["feedback"] if f["feedback_id"] == request["feedback_id"]), None)
    if focus is None:
        raise stale("현재 평가에 없는 피드백입니다.")
    outline = ctx.db.get_outline(evaluation["outline_id"])["outline"]
    history = ctx.db.messages(team_id, 3, evaluation_id=evaluation["evaluation_id"], limit=HISTORY_LIMIT)
    return {"request": request, "outline": outline, "focus": focus, "history": history}, {
        "evaluation_id": evaluation["evaluation_id"], "feedback_id": request["feedback_id"]}


def _lesson4_context(ctx: AppContext, request: dict):
    team_id = request["team_id"]
    found = ctx.db.get_outline(request["target_outline_id"])
    if found is None or not found["is_public"] or found["team_id"] == team_id:
        raise not_found("공개된 상대 글이 아닙니다.")
    target = {k: found[k] for k in ("outline_id", "team_id", "outline")}
    history = ctx.db.messages(team_id, 4, target_outline_id=found["outline_id"], mode=request["mode"], limit=HISTORY_LIMIT)
    return {"request": request, "target": target, "history": history}, {"target_outline_id": found["outline_id"]}


async def chat(ctx: AppContext, request: dict) -> dict:
    team = _student_team(ctx, request["team_id"])
    generation, mode = ctx.generation, ctx.run_mode
    async with ctx.team_lock(team["team_id"]):
        # 대기 중 평가가 바뀔 수 있으므로 잠금 안에서 맥락을 확인한다.
        build = _lesson3_context if request["lesson"] == 3 else _lesson4_context
        payload, links = build(ctx, request)
        if mode == "replay":
            saved = replay.chat(request)
            reply, expression = roles.finish_reply(request["mode"], saved["reply"]), saved["expression"]
            verdict = saved["verdict"]
        else:
            notes = {}
            reply = await roles.run_chat(ctx.llm, payload, _verdict_hint(ctx, request, links), notes)
            verdict = notes.get("verdict")
            recent = payload["history"] + [
                {"role": "user", "content": request["message"], "origin": mode},
                {"role": "assistant", "content": reply, "origin": mode},
            ]
            try:
                expression = await roles.run_g(ctx.llm, recent)
            except ApiError:
                expression = roles.guess_expression(recent)
        _commit_allowed(ctx, generation)
        base = {"team_id": team["team_id"], "lesson": request["lesson"], "mode": request["mode"], **links}
        ctx.db.save_chat_pair(base, request["message"], reply, mode, verdict)
    return {"reply": reply, "origin": mode, "expression": expression}


def _verdict_hint(ctx: AppContext, request: dict, links: dict) -> str:
    """DB에 저장된 내부 판정(평가 피드백, 학생의 최근 답변)을 대화 에이전트 힌트로 만든다."""
    focus = None
    if request["lesson"] == 3:
        focus = ctx.db.evaluation_verdicts(links["evaluation_id"]).get(links["feedback_id"])
    recent = ctx.db.recent_verdicts(request["team_id"], request["lesson"], mode=request["mode"], **links)
    return roles.verdict_hint(focus, recent)
