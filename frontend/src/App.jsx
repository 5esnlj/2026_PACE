import { useState } from "react";
import { api } from "./api.js";
import Student from "./Student.jsx";
import Teacher from "./Teacher.jsx";

export default function App() {
  const [role, setRole] = useState("student");
  const [lesson, setLesson] = useState(3);
  const [epoch, setEpoch] = useState(0);
  const [note, setNote] = useState("");

  async function reset(runMode) {
    if (!window.confirm(`데모 데이터를 초기화하고 ${runMode} 모드로 전환할까요?`)) return;
    try {
      await api.reset(runMode);
      setNote(`초기화 완료 (${runMode})`);
      setEpoch((n) => n + 1);
    } catch (e) {
      setNote(e.message);
    }
  }

  return (
    <div className="app">
      <header>
        <div className="brand">
          <img src="/turtle/logo.png" alt="거부기 로고" width="44" height="44" />
          <span>거부기</span>
        </div>
        <nav>
          <button className={role === "student" ? "on" : ""} onClick={() => setRole("student")}>학생</button>
          <button className={role === "teacher" ? "on" : ""} onClick={() => setRole("teacher")}>교사</button>
        </nav>
        <nav>
          <button className={lesson === 3 ? "on" : ""} onClick={() => setLesson(3)}>3차시</button>
          <button className={lesson === 4 ? "on" : ""} onClick={() => setLesson(4)}>4차시</button>
        </nav>
        <div className="reset">
          <button onClick={() => reset("replay")}>초기화(replay)</button>
          <button onClick={() => reset("live")}>초기화(live)</button>
        </div>
      </header>
      {note && <p className="note">{note}</p>}
      <main>
        {role === "student" ? <Student key={`s-${lesson}-${epoch}`} lesson={lesson} /> : <Teacher key={`t-${lesson}-${epoch}`} lesson={lesson} />}
      </main>
    </div>
  );
}
