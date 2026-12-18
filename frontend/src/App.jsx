import { useEffect, useState } from "react";
import { api } from "./api.js";
import Student from "./Student.jsx";
import Teacher from "./Teacher.jsx";

// Figma에 없는 시연용 조작(역할·차시 전환, 데모 초기화)은 우측 하단 플로팅 바로 분리한다.
function DemoBar({ role, setRole, lesson, setLesson, runMode, onReset }) {
  return (
    <div className="demo-bar">
      <div className="tabs">
        {[["student", "학생"], ["teacher", "교사"]].map(([k, v]) => (
          <button key={k} className={`tab ${role === k ? "on" : ""}`} onClick={() => setRole(k)}>{v}</button>
        ))}
      </div>
      <span className="sep" />
      <div className="tabs">
        {[3, 4].map((l) => (
          <button key={l} className={`tab ${lesson === l ? "on" : ""}`} onClick={() => setLesson(l)}>{l}차시</button>
        ))}
      </div>
      <span className="sep" />
      <span className="caption secondary">{runMode === "live" ? "실제 생성" : runMode === "replay" ? "예비 시연" : "-"}</span>
      <button className="btn ghost" onClick={() => onReset("replay")}>예비 시연 초기화</button>
      <button className="btn ghost" onClick={() => onReset("live")}>실제 생성 초기화</button>
    </div>
  );
}

export default function App() {
  const [role, setRole] = useState("student");
  const [lesson, setLesson] = useState(3);
  const [epoch, setEpoch] = useState(0);
  const [runMode, setRunMode] = useState(null);
  const [toast, setToast] = useState("");

  useEffect(() => {
    api.teamView(3).then((v) => setRunMode(v.run_mode)).catch(() => setRunMode(null));
  }, [epoch]);

  async function reset(mode) {
    if (!window.confirm(`데모 데이터를 초기화하고 ${mode === "live" ? "실제 생성" : "예비 시연"} 모드로 바꿀까요?`)) return;
    try {
      await api.reset(mode);
      setToast("데모를 초기화했어요.");
      setEpoch((e) => e + 1);
    } catch (e) {
      setToast(e.message);
    }
    setTimeout(() => setToast(""), 2500);
  }

  const key = `${role}-${lesson}-${epoch}`;
  return (
    <>
      {role === "student" ? <Student key={key} lesson={lesson} /> : <Teacher key={key} lesson={lesson} setLesson={setLesson} />}
      <DemoBar role={role} setRole={setRole} lesson={lesson} setLesson={setLesson} runMode={runMode} onReset={reset} />
      {toast && <div className="toast">{toast}</div>}
    </>
  );
}
