"""학생·교사 화면이 공유하는 조회 로직. DB 읽기만 하며 외부 호출과 데이터 생성은 없다."""
from ..errors import not_found


def _team_outline(db, team_id: int):
    team = db.get_team(team_id)
    if team is None:
        raise not_found("없는 모둠입니다.")
    _, outline = db.latest_outline(team_id)
    return team, outline


def team_view(db, team_id: int, lesson: int, current_context_only: bool) -> dict:
    """학생 조회는 현재 맥락의 대화만, 교사 상세는 해당 차시의 저장 기록 전체를 담는다."""
    team, outline = _team_outline(db, team_id)
    evaluation = target = None
    ctx = {}
    if lesson == 3:
        evaluation = db.latest_evaluation(team_id)
        ctx = {"evaluation_id": evaluation["evaluation_id"] if evaluation else -1}
    else:
        target = db.public_target(team_id)
        ctx = {"target_outline_id": target["outline_id"] if target else -1}
    history = db.messages(team_id, lesson, **(ctx if current_context_only else {}))
    return {"lesson": lesson, "team": team, "outline": outline, "evaluation": evaluation,
            "target": target, "history": history}


def dashboard(db, lesson: int) -> dict:
    rows = []
    for team_id in db.team_ids():
        turns, last = db.activity(team_id, lesson)
        scores = origin = None
        evaluation = db.latest_evaluation(team_id) if lesson == 3 else None
        recent = []
        if last:
            recent.append((last["created_at"], last["origin"]))
        if evaluation:
            scores = evaluation["result"]["scores"]
            recent.append((db.evaluation_time(evaluation["evaluation_id"]), evaluation["origin"]))
        if recent:
            origin = max(recent)[1]
        status = "active" if turns else ("reviewing" if evaluation else "waiting")
        rows.append({"team_id": team_id, "name": db.get_team(team_id)["name"], "scores": scores,
                     "chat_turns": turns, "status": status, "origin": origin})
    return {"lesson": lesson, "teams": rows, "total_chat_turns": sum(r["chat_turns"] for r in rows)}
