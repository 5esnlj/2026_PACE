import { useEffect, useState } from "react";
import { api } from "./api.js";
import { ChatPanel, CollapsedChat, useChat } from "./Chat.jsx";
import {
  Chip, FeedbackItem, Header, InputField, MODE_LABEL, OutlineCard, ScoreCards, matchPath, outlineItems, pathLabel,
} from "./ui.jsx";

const SAMPLE3 = ["밖에서 대화하면 시끄럽잖아."];
const SAMPLE4 = {
  critical_reading: ["전면 금지는 과하다고 생각해."],
  cross_examination: ["문제가 발생한 장소는 어디인가요?"],
  opponent_simulation: ["문제가 발생한 장소는 어디인가요?"],
};
const MODE_CARDS = [
  ["critical_reading", "이 글의 주장과 이유가 서로 잘 이어지나요?"],
  ["cross_examination", "상대 모둠에게 어떤 질문을 하면 글의 빈틈을 확인할 수 있을까요?"],
  ["opponent_simulation", "거부기가 상대 모둠이 되어 답해요. 궁금한 점을 직접 물어보세요."],
];

// JSON Pointer 경로(/claim, /reasons/0, /evidence/0/text …)로 개요 값을 읽고 쓴다.
function readPath(outline, path) {
  let v = outline;
  for (const k of path.split("/").slice(1)) v = v?.[k];
  return typeof v === "object" && v ? v.text : v ?? "";
}
function writePath(outline, path, value) {
  const copy = structuredClone(outline);
  const keys = path.split("/").slice(1);
  let o = copy;
  keys.slice(0, -1).forEach((k) => (o = o[k]));
  const last = keys[keys.length - 1];
  if (typeof o[last] === "object" && o[last]) o[last].text = value;
  else o[last] = value || (last === "counterargument" || last === "rebuttal" ? null : "");
  return copy;
}

function Lesson3({ view }) {
  const team = view.team;
  const [outline, setOutline] = useState(view.outline);
  const [evaluation, setEvaluation] = useState(null);
  const [focusId, setFocusId] = useState(null);
  const [collapsed, setCollapsed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const chat = useChat();

  function focusOn(ev, id) {
    setFocusId(id);
    const same = ev.evaluation_id === view.evaluation?.evaluation_id;
    chat.setMessages(same ? view.history.map((m) => ({ ...m })) : []);
  }

  async function evaluate(next = outline) {
    setBusy(true);
    setError("");
    try {
      const res = await api.evaluate(next);
      setOutline(next);
      setEvaluation(res);
      setCollapsed(false);
      focusOn(res, res.result.feedback[0]?.feedback_id ?? null);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const sources = Object.fromEntries(team.sources.map((s) => [s.id, s]));
  const fieldHint = {
    "/claim": "정책 제안을 한 문장으로 써요.",
    "/counterargument": "이 정책에 반대할 사람의 생각을 써요.",
    "/rebuttal": "반론에 대한 우리 모둠의 답을 써요.",
  };
  const header = (
    <Header>
      <span className="spacer" />
      <Chip tone="brand">{team.name} · {team.region}</Chip>
    </Header>
  );

  if (!evaluation) {
    // S-01 논증 개요 입력
    const items = outlineItems(outline, team);
    return (
      <>
        {header}
        <div className="page split">
          <div className="main">
            <p className="h1">논증 개요 쓰기</p>
            <p className="body-m secondary">우리 모둠의 정책 제안을 주장 · 이유 · 근거로 정리해 보세요. 다 쓰면 거부기가 점검해 줘요.</p>
            <div className="row">
              <Chip tone="brand">{team.name}</Chip>
              {[team.region, team.topic, team.problem].map((v) => <Chip key={v}>{v}</Chip>)}
            </div>
            <div className="card" style={{ gap: "var(--space-6)" }}>
              {items.filter((it) => it.path !== "/evidence").map((it) => {
                const ev = it.path.startsWith("/evidence/") ? outline.evidence[Number(it.path.split("/")[2])] : null;
                const label = ev ? `근거 · ${ev.source_ids.map((id) => `${id} ${sources[id]?.title ?? ""}`.trim()).join(", ")}` : it.label;
                const hint = fieldHint[it.path] || (ev ? "이유를 뒷받침하는 조사 결과를 써요." : "그 정책이 왜 필요한지 써요.");
                return (
                  <InputField key={it.path} label={label} hint={hint} value={readPath(outline, it.path)}
                    onChange={(v) => setOutline(writePath(outline, it.path, v))} />
                );
              })}
              {error && <div className="alert error caption">{error}</div>}
              <div className="row" style={{ justifyContent: "flex-end" }}>
                <button className="btn primary" disabled={busy} onClick={() => evaluate()}>
                  {busy ? "거부기가 점검하는 중…" : "거부기에게 점검받기"}
                </button>
              </div>
            </div>
          </div>
          <div className="side">
            <section className="card">
              <p className="h3">조사한 자료</p>
              <p className="caption muted">근거에 쓴 자료예요. 출처가 없는 근거는 거부기가 물어볼 수 있어요.</p>
              {team.sources.map((s) => (
                <div key={s.id} className="source">
                  <div className="row">
                    <Chip tone="brand">{s.kind === "field" ? "현장 조사" : "자료"}</Chip>
                    <span className="body-mm">{s.id} · {s.title}</span>
                    {s.simulated && <Chip tone="partial">SIMULATED</Chip>}
                  </div>
                  <p className="body-m secondary">{s.excerpt}</p>
                  {s.url && <a className="caption brand" href={s.url} target="_blank" rel="noreferrer">{s.url}</a>}
                </div>
              ))}
            </section>
          </div>
        </div>
      </>
    );
  }

  const focus = evaluation.result.feedback.find((f) => f.feedback_id === focusId);
  const part = focus ? pathLabel(outline, focus.path) : "";
  const send = (message) =>
    chat.send({ lesson: 3, mode: "counterargument", evaluation_id: evaluation.evaluation_id, feedback_id: focusId, message });
  const suggestions = view.run_mode === "replay" ? SAMPLE3 : [];

  if (collapsed && focus) {
    // S-03 창 줄인 화면
    return (
      <>
        {header}
        <CollapsedChat chat={chat} onReopen={() => setCollapsed(false)} onClear={() => { setFocusId(null); setCollapsed(false); }}
          contextChip={`${focus.feedback_id} · ${part}`} contextLabel="이야기 중인 질문" question={focus.question}
          opening={focus.question} onSend={send} suggestions={suggestions} />
      </>
    );
  }

  // S-02 피드백과 채팅
  const editPath = focus ? outlineItems(outline).find((it) => matchPath(it.path, focus.path))?.path : null;
  return (
    <>
      {header}
      <div className="page split">
        <div className="left">
          <section className="card">
            <div className="card-head">
              <p className="h3">전체 논증 피드백</p>
              <span className="spacer" />
              <button className="btn ghost" disabled={!focus} onClick={() => setCollapsed(true)}>창 줄이기</button>
            </div>
            <p className="caption muted">점수는 정답이 아니라, 다시 확인해 볼 곳을 알려 줘요.</p>
            <ScoreCards scores={evaluation.result.scores} />
          </section>
          <section className="card">
            <p className="h3">문장별 피드백</p>
            <p className="caption muted">이야기하고 싶은 질문을 골라 거부기와 토론해 보세요.</p>
            {evaluation.result.feedback.map((f) => (
              <FeedbackItem key={f.feedback_id} feedback={f} part={pathLabel(outline, f.path)} active={f.feedback_id === focusId}
                onTalk={() => f.feedback_id !== focusId && focusOn(evaluation, f.feedback_id)} />
            ))}
          </section>
          <section className="card">
            <p className="h3">내 개요 고치기</p>
            <p className="caption muted">모둠원과 이야기한 뒤, 고치고 싶은 칸을 직접 수정해요.</p>
            {editPath ? (
              <InputField label={`${part} · ${focus.feedback_id}`} hint="거부기가 질문을 남긴 문장이에요." value={readPath(outline, editPath)}
                onChange={(v) => setOutline(writePath(outline, editPath, v))} />
            ) : (
              <p className="body-m secondary">문장별 피드백에서 고칠 문장을 골라 주세요.</p>
            )}
            {error && <div className="alert error caption">{error}</div>}
            <button className="btn primary full" disabled={busy} onClick={() => evaluate()}>
              {busy ? "거부기가 점검하는 중…" : "수정하고 다시 피드백 받기"}
            </button>
            <button className="btn ghost full" onClick={() => setEvaluation(null)}>개요 전체 보기</button>
          </section>
        </div>
        {focus ? (
          <ChatPanel chat={chat} title={`거부기와 이야기 · ${focus.feedback_id} ${part}`} chip={<Chip tone="partial">{MODE_LABEL.counterargument}</Chip>}
            opening={focus.question} onSend={send} suggestions={suggestions}
            footnote="거부기는 정답이나 고친 문장을 알려 주지 않아요. 질문에 답하며 스스로 고쳐 보세요." />
        ) : (
          <section className="card chat-panel" style={{ justifyContent: "center", alignItems: "center" }}>
            <p className="body-m muted">문장별 피드백에서 이야기할 질문을 골라 주세요.</p>
          </section>
        )}
      </div>
    </>
  );
}

function Lesson4({ view }) {
  const team = view.team;
  const target = view.target;
  const [other, setOther] = useState(null);
  const [stage, setStage] = useState("read");
  const [collapsed, setCollapsed] = useState(false);
  const [mode, setMode] = useState("critical_reading");
  const replay = view.run_mode === "replay";
  const [argument, setArgument] = useState(replay ? SAMPLE4.critical_reading[0] : "");
  const [question, setQuestion] = useState(replay ? SAMPLE4.cross_examination[0] : "");
  const chat = useChat(view.history);

  useEffect(() => {
    // 학생 경로는 A모둠 전용이므로, 점수가 없는 4차시 상세 조회로 상대 모둠 정보만 가져온다.
    api.detail(target.team_id, 4).then((v) => setOther(v.team)).catch(() => setOther(null));
  }, [target.team_id]);

  const tname = other?.name ?? `${target.team_id}번 모둠`;
  const items = outlineItems(target.outline);
  const send = (message, m = mode) => chat.send({ lesson: 4, mode: m, target_outline_id: target.outline_id, message });
  const opening = `${tname}은 "${target.outline.claim}"라고 주장했어. 이 글에서 가장 설득력 있는 부분은 어디야?`;
  const header = (
    <Header>
      <span className="spacer" />
      <Chip tone="brand">{team.name} · {team.region}</Chip>
    </Header>
  );

  if (stage === "read") {
    // S-04 상대 모둠의 정책 제안 확인
    return (
      <>
        {header}
        <div className="page">
          <div className="centered">
            <div className="title-row">
              <p className="h1">상대 모둠의 정책 제안</p>
              <Chip tone="partial">내가 반대할 글</Chip>
            </div>
            <p className="body-m secondary">{tname}이 쓴 글이에요. 천천히 읽고 어떤 점이 설득력 있는지, 부족한지 생각해 보세요.</p>
            {other && (
              <div className="row">
                <Chip tone="brand">{other.name}</Chip>
                {[other.region, other.topic, other.problem].map((v) => <Chip key={v}>{v}</Chip>)}
                <Chip>이해관계자 · {other.stakeholders.join(" · ")}</Chip>
              </div>
            )}
            {items.map((it) => <OutlineCard key={it.path} {...it} />)}
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button className="btn primary" onClick={() => setStage("talk")}>거부기와 비판적으로 읽기</button>
            </div>
          </div>
        </div>
      </>
    );
  }

  const suggestions = replay ? SAMPLE4[mode] : [];
  const modeQuestion = MODE_CARDS.find(([k]) => k === mode)[1];

  if (collapsed) {
    // S-06 창 줄인 화면
    return (
      <>
        {header}
        <CollapsedChat chat={chat} onReopen={() => setCollapsed(false)} contextChip={MODE_LABEL[mode]} contextLabel="이야기 중인 질문"
          question={modeQuestion} opening={opening} onSend={send} suggestions={suggestions} />
      </>
    );
  }

  async function sendBoth() {
    if (argument.trim() && (await send(argument, "critical_reading"))) setArgument("");
    if (question.trim() && (await send(question, "cross_examination"))) setQuestion("");
  }

  // S-05 비판적 읽기와 반대 측 검토
  return (
    <>
      {header}
      <div className="page split">
        <div className="left">
          <section className="card">
            <div className="card-head">
              <p className="h3">상대 모둠의 개요 · {tname}</p>
              <span className="spacer" />
              <button className="btn ghost" onClick={() => setCollapsed(true)}>창 줄이기</button>
            </div>
            <p className="caption muted">내가 반대할 글이에요. 비어 있는 칸도 눈여겨보세요.</p>
            {items.map((it) => <OutlineCard key={it.path} {...it} />)}
          </section>
          <section className="card">
            <p className="h3">거부기의 질문</p>
            <p className="caption muted">상대 글을 읽고 아래 질문 중 하나를 골라 거부기와 이야기해 보세요.</p>
            {MODE_CARDS.map(([k, q]) => (
              <button key={k} className={`mode-card ${mode === k ? "on" : ""}`} onClick={() => setMode(k)}>
                <Chip tone="brand">{MODE_LABEL[k]}</Chip>
                <span className="body-m">{q}</span>
              </button>
            ))}
          </section>
          <section className="card">
            <p className="h3">우리 모둠의 반대 입론과 질문</p>
            <p className="caption muted">반대 측 논증과 상대 모둠에게 할 질문을 써 보세요.</p>
            <InputField label="반대 측 논증" hint="상대 글에 반대하는 이유를 써요. (비판적 읽기로 보내요)" value={argument} onChange={setArgument} />
            <InputField label="상대 모둠에게 할 질문" hint="상대가 답해야 할 질문을 써요. (반대 신문으로 보내요)" value={question} onChange={setQuestion} />
            <button className="btn primary full" disabled={chat.busy || (!argument.trim() && !question.trim())} onClick={sendBoth}>
              거부기에게 보내기
            </button>
          </section>
        </div>
        <ChatPanel chat={chat} title={`거부기와 이야기 · ${MODE_LABEL[mode]}`} chip={<Chip tone="info">4차시 · {tname} 글</Chip>}
          opening={opening} onSend={(m) => send(m)} suggestions={suggestions}
          footnote="거부기는 상대 글을 대신 평가하지 않아요. 질문으로 생각을 도와요." />
      </div>
    </>
  );
}

export default function Student({ lesson }) {
  const [view, setView] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setView(null);
    setError("");
    api.teamView(lesson).then(setView).catch((e) => setError(e.message));
  }, [lesson]);

  if (!view) {
    return (
      <>
        <Header />
        <div className="page">{error ? <div className="alert error">{error}</div> : <p className="muted">불러오는 중…</p>}</div>
      </>
    );
  }
  return lesson === 3 ? <Lesson3 view={view} /> : <Lesson4 view={view} />;
}
