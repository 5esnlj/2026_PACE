import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import Turtle from "./Turtle.jsx";

// buildRequest(message)가 /api/chat 요청 본문을 만든다. suggestions는 replay 시연용 예시 문장이다.
export default function Chat({ buildRequest, initial = [], suggestions = [], disabled }) {
  const [messages, setMessages] = useState(initial);
  const [expression, setExpression] = useState("neutral");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const end = useRef(null);

  useEffect(() => end.current?.scrollIntoView({ behavior: "smooth" }), [messages, busy]);

  async function send(message) {
    const content = message.trim();
    if (!content || busy) return;
    setBusy(true);
    setError("");
    try {
      const res = await api.chat(buildRequest(content));
      setMessages((m) => [...m, { role: "user", content }, { role: "assistant", content: res.reply }]);
      setExpression(res.expression);
      setText("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="chat">
      <Turtle expression={busy ? "curious" : expression} />
      <div className="chat-body">
        <div className="bubbles">
          {messages.length === 0 && <p className="muted">거부기에게 생각을 말해 보세요.</p>}
          {messages.map((m, i) => (
            <div key={i} className={`bubble ${m.role}`}>
              {m.content}
            </div>
          ))}
          {busy && <div className="bubble assistant muted">거부기가 생각 중…</div>}
          <div ref={end} />
        </div>
        {error && <p className="error">{error}</p>}
        {suggestions.length > 0 && (
          <div className="chips">
            {suggestions.map((s) => (
              <button key={s} type="button" className="chip" onClick={() => setText(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(text);
          }}
        >
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="메시지 입력" disabled={disabled || busy} />
          <button className="primary" disabled={disabled || busy || !text.trim()}>
            보내기
          </button>
        </form>
      </div>
    </div>
  );
}
