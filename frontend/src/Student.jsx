import { useEffect, useState } from "react";
import { api } from "./api.js";
import Chat from "./Chat.jsx";

const CRITERIA = { validity: "타당성", reliability: "신뢰성", appropriateness: "적절성", fairness: "공정성" };
const LEVEL = ["미흡", "보통", "우수"];
const MODES = { critical_reading: "비판적 읽기", cross_examination: "반대 입론 점검", opponent_simulation: "상대 모둠 시뮬레이션" };
const SAMPLE3 = ["밖에서 대화하면 시끄럽잖아."];
const SAMPLE4 = ["전면 금지는 과하다고 생각해.", "문제가 발생한 장소는 어디인가요?"];

function OutlineView({ outline }) {
  return (
    <dl className="outline">
      <dt>주장</dt><dd>{outline.claim}</dd>
      <dt>이유</dt><dd>{outline.reasons.join(" / ")}</dd>
      <dt>근거</dt><dd>{outline.evidence.map((e) => e.text).join(" / ") || "-"}</dd>
      <dt>예상 반론</dt><dd>{outline.counterargument || "-"}</dd>
      <dt>재반박</dt><dd>{outline.rebuttal || "-"}</dd>
    </dl>
  );
}

function OutlineEditor({ outline, onChange }) {
  const set = (patch) => onChange({ ...outline, ...patch });
  return (
    <div className="editor">
      <label>주장<textarea value={outline.claim} onChange={(e) => set({ claim: e.target.value })} /></label>
      <label>이유 (줄바꿈으로 구분)
        <textarea value={outline.reasons.join("\n")} onChange={(e) => set({ reasons: e.target.value.split("\n").filter((s) => s.trim()) })} />
      </label>
      {outline.evidence.map((ev, i) => (
        <label key={i}>근거 {i + 1}
          <textarea value={ev.text} onChange={(e) => set({ evidence: outline.evidence.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)) })} />
        </label>
      ))}
      <label>예상 반론<textarea value={outline.counterargument || ""} onChange={(e) => set({ counterargument: e.target.value || null })} /></label>
      <label>재반박<textarea value={outline.rebuttal || ""} onChange={(e) => set({ rebuttal: e.target.value || null })} /></label>
    </div>
  );
}

function Scores({ scores }) {
  return (
    <div className="scores">
      {Object.entries(CRITERIA).map(([k, label]) => (
        <span key={k} className={`score s${scores[k] ?? "n"}`}>
          {label} {scores[k] == null ? "보류" : LEVEL[scores[k]]}
        </span>
      ))}
    </div>
  );
}

function Lesson3({ view, reload, setError }) {
  const [outline, setOutline] = useState(view.outline);
  const [evaluation, setEvaluation] = useState(view.evaluation);
  const [focusId, setFocusId] = useState(null);
  const [busy, setBusy] = useState(false);

  async function evaluate() {
    setBusy(true);
    setError("");
    try {
      const res = await api.evaluate(outline);
      setEvaluation(res);
      setFocusId(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const focus = evaluation?.result.feedback.find((f) => f.feedback_id === focusId);
  return (
    <div className="grid">
      <section className="card">
        <h2>내 개요 <small>{view.team.name} · {view.team.topic}</small></h2>
        <OutlineEditor outline={outline} onChange={setOutline} />
        <button className="primary" onClick={evaluate} disabled={busy}>{busy ? "평가 중…" : "거부기에게 평가받기"}</button>
      </section>
      <section className="card">
        <h2>평가 결과</h2>
        {!evaluation ? <p className="muted">아직 평가 전입니다.</p> : (
          <>
            <Scores scores={evaluation.result.scores} />
            <ul className="feedback">
              {evaluation.result.feedback.map((f) => (
                <li key={f.feedback_id} className={f.feedback_id === focusId ? "on" : ""}>
                  <button onClick={() => setFocusId(f.feedback_id)}>
                    <strong>{f.issue}</strong>
                    <span>{f.question}</span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
      <section className="card wide">
        <h2>거부기와 대화</h2>
        {focus ? (
          <Chat
            key={`${evaluation.evaluation_id}-${focusId}`}
            buildRequest={(message) => ({ lesson: 3, mode: "counterargument", evaluation_id: evaluation.evaluation_id, feedback_id: focusId, message })}
            initial={evaluation.evaluation_id === view.evaluation?.evaluation_id ? view.history : []}
            suggestions={view.run_mode === "replay" ? SAMPLE3 : []}
          />
        ) : <p className="muted">평가 결과에서 피드백을 선택하면 대화를 시작할 수 있어요.</p>}
      </section>
    </div>
  );
}

function Lesson4({ view }) {
  const [mode, setMode] = useState("critical_reading");
  return (
    <div className="grid">
      <section className="card">
        <h2>상대 모둠 개요 <small>{view.target.team_id}번 모둠</small></h2>
        <OutlineView outline={view.target.outline} />
      </section>
      <section className="card">
        <h2>대화 모드</h2>
        <div className="tabs">
          {Object.entries(MODES).map(([k, label]) => (
            <button key={k} className={mode === k ? "on" : ""} onClick={() => setMode(k)}>{label}</button>
          ))}
        </div>
        <Chat
          key={mode}
          buildRequest={(message) => ({ lesson: 4, mode, target_outline_id: view.target.outline_id, message })}
          suggestions={view.run_mode === "replay" ? SAMPLE4 : []}
        />
      </section>
    </div>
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

  if (error && !view) return <p className="error">{error}</p>;
  if (!view) return <p className="muted">불러오는 중…</p>;
  return (
    <>
      {error && <p className="error">{error}</p>}
      <p className="muted">실행 모드: <b>{view.run_mode === "replay" ? "예비 시연(replay)" : "실제 생성(live)"}</b></p>
      {lesson === 3 ? <Lesson3 view={view} setError={setError} /> : <Lesson4 view={view} />}
    </>
  );
}
