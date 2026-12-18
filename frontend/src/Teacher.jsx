import { useEffect, useState } from "react";
import { api } from "./api.js";
import {
  Alert, Chip, ChatBubble, FeedbackItem, Header, OutlineCard, ScoreCards, ScoreChip, ScoreLegend, StatusBadge, TeamFacts,
  matchPath, outlineItems, pathLabel,
} from "./ui.jsx";

const CRITERIA_KEYS = ["validity", "reliability", "appropriateness", "fairness"];

function Summary({ items }) {
  return (
    <div className="summary">
      {items.map(([label, value, note]) => (
        <div key={label} className="card">
          <p className="caption secondary">{label}</p>
          <p className="display">{value}</p>
          <p className="caption secondary">{note}</p>
        </div>
      ))}
    </div>
  );
}

// T-01 / T-03 모둠별 활동 현황
function TeamList({ lesson, data, targets, onOpen }) {
  const teams = data.teams;
  const count = (s) => teams.filter((t) => t.status === s).length;
  const name = (id) => teams.find((t) => t.team_id === id)?.name ?? `${id}번 모둠`;
  const summary = lesson === 3
    ? [["모둠 수", teams.length, "3차시에 참여하는 모둠"], ["총 학생 발화", data.total_chat_turns, "거부기와 나눈 학생 발화 수"],
       ["평가 후", count("reviewing"), "거부기의 점검 결과를 받은 모둠"], ["대화 중", count("active"), "지금 거부기와 이야기하는 모둠"]]
    : [["모둠 수", teams.length, "4차시에 참여하는 모둠"], ["총 학생 발화", data.total_chat_turns, "거부기와 나눈 학생 발화 수"],
       ["읽는 중", count("reviewing"), "상대 모둠 글을 읽고 있는 모둠"], ["대화 중", count("active"), "지금 거부기와 이야기하는 모둠"]];
  return (
    <div className="page">
      <div className="wide">
        <div className="title-row">
          <p className="h1">모둠별 활동 현황</p>
          <Chip tone="brand">{lesson}차시</Chip>
        </div>
        <p className="body-m secondary">
          {lesson === 3
            ? "학생의 개요, 거부기의 평가, 대화 기록은 저장되고, 이곳에서 모둠별 진행 상황을 확인해요."
            : "상대 모둠의 글을 읽고 거부기와 나눈 비판적 읽기 · 질문 기록을 모아 봐요. 4차시에는 점수가 없어요."}
        </p>
        <Summary items={summary} />
        <section className="card">
          <div className="card-head">
            <p className="h3">모둠 목록</p>
            <span className="spacer" />
            <span className="caption secondary">행을 누르면 모둠 상세를 볼 수 있어요</span>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>모둠</th>
                {lesson === 3 && ["타당성", "신뢰성", "적절성", "공정성"].map((c) => <th key={c}>{c}</th>)}
                <th>학생 발화</th>
                <th>상태</th>
              </tr>
            </thead>
            <tbody>
              {teams.map((t) => (
                <tr key={t.team_id} onClick={() => onOpen(t)}>
                  <td className="body-mm">{lesson === 3 || !targets[t.team_id] ? t.name : `${t.name} → ${name(targets[t.team_id])} 글`}</td>
                  {lesson === 3 && CRITERIA_KEYS.map((k) => (
                    <td key={k}>{t.scores ? <ScoreChip score={t.scores[k]} /> : <span className="caption muted">-</span>}</td>
                  ))}
                  <td className="body-m">{t.chat_turns}</td>
                  <td><StatusBadge status={t.status} lesson={lesson} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {lesson === 3 ? (
            <div className="row">
              <span className="caption secondary">점수 보는 법</span>
              <ScoreLegend />
              <span className="caption secondary">점수는 정답이 아니라 확인이 필요한 곳을 알려 주는 참고 자료예요.</span>
            </div>
          ) : (
            <p className="caption secondary">4차시에는 점수를 매기지 않아요. 상대 모둠의 점수도 보여 주지 않아요.</p>
          )}
        </section>
      </div>
    </div>
  );
}

function History({ history, chip }) {
  return (
    <section className="card">
      <div className="card-head">
        <p className="h3">대화 기록</p>
        {chip}
      </div>
      {history.length === 0 ? <p className="body-m muted">아직 대화 기록이 없어요.</p> : history.map((m, i) => <ChatBubble key={i} message={m} />)}
    </section>
  );
}

// T-02 / T-04 모둠 상세
function TeamDetail({ lesson, row, teams, onBack }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.detail(row.team_id, lesson).then(setD).catch((e) => setError(e.message));
  }, [row.team_id, lesson]);

  if (!d) return <div className="page"><div className="wide">{error ? <Alert error>{error}</Alert> : <p className="muted">불러오는 중…</p>}</div></div>;

  const feedback = d.evaluation?.result.feedback ?? [];
  const flagOf = (path) => {
    const f = feedback.find((x) => matchPath(path, x.path));
    return f ? `${f.feedback_id} · 거부기 질문` : null;
  };
  const tname = d.target ? teams.find((t) => t.team_id === d.target.team_id)?.name ?? `${d.target.team_id}번 모둠` : "";
  const userTurns = d.history.filter((m) => m.role === "user").length;
  const reliabilityHeld = d.evaluation && d.evaluation.result.scores.reliability == null;

  return (
    <div className="page">
      <div className="wide">
        <div><button className="btn ghost" onClick={onBack}>← 모둠 목록으로</button></div>
        <div className="title-row">
          <p className="h1">{d.team.name} · {d.team.region}</p>
          <StatusBadge status={row.status} lesson={lesson} />
          <Chip tone="brand">{lesson}차시</Chip>
        </div>
        <div className="split" style={{ padding: 0 }}>
          <div className="main" style={{ gap: "var(--space-4)" }}>
            <TeamFacts team={d.team} />
            {lesson === 3 ? (
              <>
                <p className="h3">제출한 개요</p>
                {outlineItems(d.outline, d.team).map((it) => <OutlineCard key={it.path} {...it} flag={flagOf(it.path)} />)}
                <History history={d.history} chip={d.evaluation && <Chip tone="info">평가 #{d.evaluation.evaluation_id}</Chip>} />
              </>
            ) : (
              <>
                <p className="h3">읽은 상대 글{tname && ` · ${tname}`}</p>
                {d.target ? outlineItems(d.target.outline).map((it) => <OutlineCard key={it.path} {...it} />) : <p className="body-m muted">배정된 상대 글이 없어요.</p>}
                <History history={d.history} chip={<Chip tone="info">4차시 대화</Chip>} />
              </>
            )}
          </div>
          <div className="side">
            {lesson === 3 ? (
              <>
                <section className="card">
                  <p className="h3">거부기의 평가 결과</p>
                  {d.evaluation ? (
                    <>
                      <ScoreCards scores={d.evaluation.result.scores} />
                      {reliabilityHeld && (
                        <Alert title="외부 검색 확인">출처를 외부 검색으로 확인하지 못해 신뢰성은 판단을 보류했어요.</Alert>
                      )}
                      <p className="caption muted">생성 방식 · {d.evaluation.origin === "live" ? "실제 생성" : "예비 시연"}</p>
                    </>
                  ) : (
                    <p className="body-m muted">아직 평가를 받지 않았어요.</p>
                  )}
                </section>
                {feedback.length > 0 && (
                  <section className="card">
                    <p className="h3">문장별 피드백</p>
                    {feedback.map((f) => <FeedbackItem key={f.feedback_id} feedback={f} part={pathLabel(d.outline, f.path)} />)}
                  </section>
                )}
              </>
            ) : (
              <section className="card">
                <p className="h3">4차시 활동 요약</p>
                <div className="stat-row"><span className="body-m secondary">학생 발화</span><span className="body-mm">{userTurns}회</span></div>
                <div className="stat-row"><span className="body-m secondary">거부기 응답</span><span className="body-mm">{d.history.length - userTurns}회</span></div>
                <div className="stat-row"><span className="body-m secondary">읽은 상대 글</span><span className="body-mm">{tname || "-"}</span></div>
                <Alert title="점수 없음">4차시는 점수를 매기지 않아요. 상대 모둠의 점수도 보여 주지 않아요.</Alert>
              </section>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Teacher({ lesson, setLesson }) {
  const [data, setData] = useState(null);
  const [targets, setTargets] = useState({});
  const [open, setOpen] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setData(null);
    setOpen(null);
    setError("");
    api.dashboard(lesson).then(async (res) => {
      setData(res);
      if (lesson === 4) {
        const details = await Promise.all(res.teams.map((t) => api.detail(t.team_id, 4).catch(() => null)));
        setTargets(Object.fromEntries(details.filter((x) => x?.target).map((x) => [x.team.team_id, x.target.team_id])));
      }
    }).catch((e) => setError(e.message));
  }, [lesson]);

  return (
    <>
      <Header>
        <span className="divider-v" />
        <div className="tabs">
          {[3, 4].map((l) => (
            <button key={l} className={`tab ${lesson === l ? "on" : ""}`} onClick={() => setLesson(l)}>{l}차시</button>
          ))}
        </div>
        <span className="spacer" />
        <Chip>교사 모드</Chip>
      </Header>
      {error ? (
        <div className="page"><div className="wide"><Alert error>{error}</Alert></div></div>
      ) : !data ? (
        <div className="page"><p className="muted">불러오는 중…</p></div>
      ) : open ? (
        <TeamDetail lesson={lesson} row={open} teams={data.teams} onBack={() => setOpen(null)} />
      ) : (
        <TeamList lesson={lesson} data={data} targets={targets} onOpen={setOpen} />
      )}
    </>
  );
}
