import { useEffect, useState } from "react";
import { api } from "./api.js";

const CRITERIA = { validity: "타당성", reliability: "신뢰성", appropriateness: "적절성", fairness: "공정성" };
const STATUS = { waiting: "대기", reviewing: "검토 중", active: "진행 중" };
const level = (v) => (v == null ? "-" : ["미흡", "보통", "우수"][v]);

export default function Teacher({ lesson }) {
  const [data, setData] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");

  const load = () => {
    setError("");
    api.dashboard(lesson).then(setData).catch((e) => setError(e.message));
  };
  useEffect(() => {
    setDetail(null);
    load();
  }, [lesson]);

  async function open(teamId) {
    try {
      setDetail(await api.detail(teamId, lesson));
    } catch (e) {
      setError(e.message);
    }
  }

  if (error && !data) return <p className="error">{error}</p>;
  if (!data) return <p className="muted">불러오는 중…</p>;
  return (
    <div className="grid">
      <section className="card wide">
        <h2>모둠 현황 <small>총 대화 {data.total_chat_turns}회</small> <button onClick={load}>새로고침</button></h2>
        {error && <p className="error">{error}</p>}
        <table>
          <thead>
            <tr><th>모둠</th>{Object.values(CRITERIA).map((c) => <th key={c}>{c}</th>)}<th>대화</th><th>상태</th></tr>
          </thead>
          <tbody>
            {data.teams.map((t) => (
              <tr key={t.team_id} onClick={() => open(t.team_id)}>
                <td>{t.name}</td>
                {Object.keys(CRITERIA).map((k) => <td key={k}>{t.scores ? level(t.scores[k]) : "-"}</td>)}
                <td>{t.chat_turns}</td>
                <td><span className={`badge ${t.status}`}>{STATUS[t.status]}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      {detail && (
        <section className="card wide">
          <h2>{detail.team.name} 상세 <small>{detail.team.topic}</small></h2>
          <p><b>주장</b> {detail.outline.claim}</p>
          {detail.evaluation && <ul>{detail.evaluation.result.feedback.map((f) => <li key={f.feedback_id}>{f.issue}</li>)}</ul>}
          <h3>대화 기록</h3>
          {detail.history.length === 0 ? <p className="muted">대화 기록이 없습니다.</p> : (
            <div className="bubbles">
              {detail.history.map((m, i) => <div key={i} className={`bubble ${m.role}`}>{m.content}</div>)}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
