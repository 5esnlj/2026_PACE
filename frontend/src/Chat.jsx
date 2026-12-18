import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import { Avatar, Chip, ChatBubble, EXPRESSION } from "./ui.jsx";

// 대화 상태는 창 줄이기/다시 열기 사이에도 유지되도록 상위 화면이 보관한다.
export function useChat(initial = []) {
  const [messages, setMessages] = useState(initial);
  const [expression, setExpression] = useState("neutral");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function send(body) {
    const content = body.message.trim();
    if (!content || busy) return false;
    setBusy(true);
    setError("");
    setMessages((m) => [...m, { role: "user", content }]);
    try {
      const res = await api.chat({ ...body, message: content });
      setMessages((m) => [...m, { role: "assistant", content: res.reply, expression: res.expression }]);
      setExpression(res.expression);
      return true;
    } catch (e) {
      setMessages((m) => m.slice(0, -1));
      setError(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return { messages, setMessages, expression: busy ? "curious" : expression, busy, error, send };
}

function Messages({ chat, opening }) {
  const end = useRef(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [chat.messages, chat.busy]);
  return (
    <div className="messages">
      {opening && <ChatBubble message={{ role: "assistant", content: opening }} />}
      {chat.messages.map((m, i) => <ChatBubble key={i} message={m} />)}
      {chat.busy && <ChatBubble message={{ role: "assistant", content: "거부기가 생각 중…", expression: "curious", thinking: true }} />}
      <div ref={end} />
    </div>
  );
}

function Composer({ chat, onSend, suggestions }) {
  const [text, setText] = useState("");
  async function submit(e) {
    e.preventDefault();
    if (await onSend(text)) setText("");
  }
  return (
    <>
      {chat.error && <div className="alert error caption">{chat.error}</div>}
      {suggestions?.length > 0 && (
        <div className="suggestions">
          <span className="caption muted">예비 시연 문장</span>
          {suggestions.map((s) => (
            <button key={s} type="button" className="chip brand" onClick={() => setText(s)}>{s}</button>
          ))}
        </div>
      )}
      <form className="composer" onSubmit={submit}>
        <input className="body-m" value={text} onChange={(e) => setText(e.target.value)} placeholder="생각을 적어 보세요" disabled={chat.busy} />
        <button className="btn-icon primary" aria-label="보내기" disabled={chat.busy || !text.trim()}>↑</button>
      </form>
    </>
  );
}

// S-02 / S-05 오른쪽 채팅 패널
export function ChatPanel({ chat, title, chip, opening, onSend, suggestions, footnote }) {
  return (
    <section className="card chat-panel">
      <div className="chat-top">
        <Avatar expression={chat.expression} size={48} />
        <p className="h3">{title}</p>
        <span className="spacer" />
        {chip}
      </div>
      <div className="divider" />
      <Messages chat={chat} opening={opening} />
      <Composer chat={chat} onSend={onSend} suggestions={suggestions} />
      <p className="caption secondary">{footnote}</p>
    </section>
  );
}

// S-03 / S-06 창 줄인 화면: 큰 거부기 표정 + 채팅
export function CollapsedChat({ chat, onReopen, onClear, contextChip, contextLabel, question, opening, onSend, suggestions }) {
  return (
    <div className="split fill page">
      <div className="left narrow">
        <button className="btn outline full" onClick={onReopen}>창 다시 열기</button>
        <div className="expression-box">
          <Avatar expression={chat.expression} size={240} large />
          <p className="h3">거부기</p>
          <p className="caption secondary">{chat.busy ? "생각하는 중" : EXPRESSION[chat.expression]}</p>
        </div>
      </div>
      <section className="card chat-panel">
        <div className="context-row">
          <div className="context">
            <div className="row">
              <Chip tone="brand">{contextChip}</Chip>
              <span className="caption muted">{contextLabel}</span>
            </div>
            <p className="body-m">{question}</p>
          </div>
          {onClear && <button className="btn-icon outline" aria-label="대화 닫기" onClick={onClear}>✕</button>}
        </div>
        <div className="chat-box">
          <p className="caption secondary">거부기와의 채팅</p>
          <Messages chat={chat} opening={opening} />
        </div>
        <Composer chat={chat} onSend={onSend} suggestions={suggestions} />
      </section>
    </div>
  );
}
