// Figma 「거부기 시스템」 페이지의 공용 컴포넌트
export const CRITERIA = { validity: "타당성", reliability: "신뢰성", appropriateness: "적절성", fairness: "공정성" };

const SCORE = {
  2: { cls: "met", icon: "✓", label: "충족" },
  1: { cls: "partial", icon: "◐", label: "부분 충족" },
  0: { cls: "unmet", icon: "✕", label: "미충족" },
  null: { cls: "hold", icon: "−", label: "판단 보류" },
};

export const EXPRESSION = {
  neutral: "질문을 기다리는 중",
  curious: "궁금해하는 중",
  happy: "기뻐하는 중",
  proud: "뿌듯해하는 중",
  sad: "아쉬워하는 중",
  angry: "화가 난 중",
  shocked: "깜짝 놀란 중",
};

export const MODE_LABEL = {
  counterargument: "예상 반론 생각하기",
  critical_reading: "비판적 읽기",
  cross_examination: "반대 신문",
  opponent_simulation: "상대 모둠 역할",
};

export function Header({ children }) {
  return (
    <header className="header">
      <img className="logo" src="/turtle/logo.png" alt="거부기" />
      {children}
    </header>
  );
}

export function Chip({ tone = "", children, ...rest }) {
  return <span className={`chip ${tone}`} {...rest}>{children}</span>;
}

export function ScoreChip({ score }) {
  const s = SCORE[score ?? "null"];
  return (
    <Chip tone={s.cls}>
      <span className="icon">{s.icon}</span>
      {s.label}
    </Chip>
  );
}

export function ScoreLegend() {
  return [2, 1, 0, null].map((s) => <ScoreChip key={String(s)} score={s} />);
}

export function ScoreCards({ scores }) {
  return (
    <div className="scores">
      {Object.entries(CRITERIA).map(([k, label]) => (
        <div key={k} className="score-card">
          <p className="body-mm">{label}</p>
          <ScoreChip score={scores[k]} />
        </div>
      ))}
    </div>
  );
}

const STATUS = {
  3: { active: ["brand", "대화 중"], reviewing: ["info", "평가 후"], waiting: ["hold", "평가 전"] },
  4: { active: ["brand", "대화 중"], reviewing: ["info", "읽는 중"], waiting: ["hold", "활동 전"] },
};
export function StatusBadge({ status, lesson }) {
  const [tone, label] = STATUS[lesson][status] || ["hold", status];
  return (
    <Chip tone={tone}>
      <span className="dot" />
      {label}
    </Chip>
  );
}

export function Avatar({ expression = "neutral", size = 40, large = false }) {
  const name = EXPRESSION[expression] ? expression : "neutral";
  return (
    <div className={`avatar ${large ? "lg" : ""}`} style={{ width: size, height: size }}>
      <img src={`/turtle/${name}.png`} alt={`거부기 · ${EXPRESSION[name]}`} />
    </div>
  );
}

export function ChatBubble({ message }) {
  if (message.role === "user") {
    return (
      <div className="bubble-row user">
        <div className="bubble user body-m">{message.content}</div>
      </div>
    );
  }
  return (
    <div className="bubble-row">
      <Avatar expression={message.expression} />
      <div className="bubble-content">
        <p className="caption-m secondary">거부기</p>
        <div className={`bubble assistant body-m ${message.thinking ? "thinking" : ""}`}>{message.content}</div>
      </div>
    </div>
  );
}

export function InputField({ label, hint, value, onChange, placeholder }) {
  return (
    <label className="field">
      <span className="body-mm">{label}</span>
      {hint && <span className="caption secondary">{hint}</span>}
      <textarea value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

export function OutlineCard({ label, text, emptyText = "아직 쓰지 않았어요.", flag, sources }) {
  const empty = !text;
  return (
    <div className={`outline-card ${empty ? "empty" : ""} ${flag ? "flagged" : ""}`}>
      <div className="card-head">
        <p className="caption-m label">{label}</p>
        <span className="spacer" />
        {flag && <Chip tone="partial">{flag}</Chip>}
      </div>
      <p className="body-l text">{empty ? emptyText : text}</p>
      {sources?.length > 0 && (
        <div className="row">
          <span className="caption secondary">출처</span>
          {sources.map((s) => <Chip key={s}>{s}</Chip>)}
        </div>
      )}
    </div>
  );
}

// 개요(JSON Pointer 경로)를 화면용 항목 목록으로 펼친다.
export function outlineItems(outline, team) {
  const src = Object.fromEntries((team?.sources || []).map((s) => [s.id, `${s.id} · ${s.title}`]));
  const items = [{ path: "/claim", label: "주장", text: outline.claim }];
  outline.reasons.forEach((r, i) => items.push({ path: `/reasons/${i}`, label: `이유 ${i + 1}`, text: r }));
  if (outline.evidence.length === 0) items.push({ path: "/evidence", label: "근거", text: "", emptyText: "아직 제시된 근거가 없어요." });
  outline.evidence.forEach((e, i) =>
    items.push({ path: `/evidence/${i}/text`, label: "근거", text: e.text, sources: e.source_ids.map((id) => src[id] || id) }),
  );
  items.push({ path: "/counterargument", label: "예상 반론", text: outline.counterargument || "" });
  items.push({ path: "/rebuttal", label: "재반박", text: outline.rebuttal || "" });
  return items;
}

export function matchPath(itemPath, path) {
  return path === itemPath || path.startsWith(itemPath + "/") || itemPath.startsWith(path + "/");
}

export function pathLabel(outline, path) {
  return outlineItems(outline).find((it) => matchPath(it.path, path))?.label || path;
}

export function FeedbackItem({ feedback, part, active, onTalk }) {
  return (
    <div className={`feedback ${active ? "on" : ""}`}>
      <div className="row">
        <Chip>{feedback.feedback_id}</Chip>
        <span className="body-mm brand">{part}</span>
        {feedback.criteria.map((c) => <Chip key={c} tone="info">{CRITERIA[c]}</Chip>)}
      </div>
      <p className="body-mm">{feedback.issue}</p>
      <p className="caption secondary">고칠 목표 · {feedback.revision_goal}</p>
      <div className="question-box">
        <p className="caption-m brand">거부기의 질문</p>
        <p className="body-m">{feedback.question}</p>
      </div>
      {onTalk && (
        <button className={`btn full ${active ? "primary" : "outline"}`} onClick={onTalk}>
          {active ? "이야기 중" : "이 질문으로 이야기하기"}
        </button>
      )}
    </div>
  );
}

export function Alert({ title, error = false, children }) {
  return (
    <div className={`alert ${error ? "error" : ""}`}>
      {title && <p className="caption-m">ⓘ {title}</p>}
      <p className="caption">{children}</p>
    </div>
  );
}

export function TeamFacts({ team }) {
  return (
    <div className="card">
      <div className="facts">
        {[["지역", team.region], ["주제", team.topic], ["문제 상황", team.problem]].map(([k, v]) => (
          <div key={k}>
            <span className="caption secondary">{k}</span>
            <span className="body-mm">{v}</span>
          </div>
        ))}
        <div>
          <span className="caption secondary">이해관계자</span>
          <div className="row">{team.stakeholders.map((s) => <Chip key={s}>{s}</Chip>)}</div>
        </div>
      </div>
    </div>
  );
}
