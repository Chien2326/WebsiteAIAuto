import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";

const WELCOME = "Xin chào! Mình là trợ lý C9Studio. Bạn cần hỗ trợ tạo ảnh, video, website hay tài khoản?";
const SUGGESTIONS = ["C9Studio có những công cụ nào?", "Tôi muốn mua credit", "Cách xem sản phẩm đã tạo?"];

export function ChatWidget({ className = "" }) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([{ role: "assistant", content: WELCOME }]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const listRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    if (open) {
      listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
      inputRef.current?.focus();
    }
  }, [open, messages, sending]);

  async function send(text = draft) {
    const content = text.trim();
    if (!content || sending) return;
    const userMessage = { role: "user", content };
    const nextMessages = [...messages, userMessage];
    setMessages(nextMessages);
    setDraft("");
    setSending(true);
    try {
      const result = await api("/api/chat", {
        method: "POST",
        body: JSON.stringify({ messages: nextMessages.slice(-12) }),
      });
      setMessages((current) => [...current, { role: "assistant", content: result.reply }]);
    } catch (error) {
      setMessages((current) => [...current, {
        role: "assistant",
        content: `${error.message} Bạn cũng có thể gửi yêu cầu qua trang Liên hệ.`,
        isError: true,
      }]);
    } finally {
      setSending(false);
    }
  }

  function resetChat() {
    if (sending) return;
    setMessages([{ role: "assistant", content: WELCOME }]);
  }

  return <div className={`chat-widget ${className}`.trim()}>
    {open && <section className="chat-panel" aria-label="Trò chuyện với trợ lý AI">
      <header className="chat-header">
        <span className="chat-bot-avatar" aria-hidden="true">W</span>
        <div><strong>Trợ lý C9Studio</strong><small><i /> Đang sẵn sàng hỗ trợ</small></div>
        <button type="button" className="chat-new-button" onClick={resetChat} disabled={sending} aria-label="Cuộc trò chuyện mới" title="Cuộc trò chuyện mới">↻</button>
        <button type="button" className="chat-close-button" onClick={() => setOpen(false)} aria-label="Đóng cửa sổ chat">×</button>
      </header>
      <div className="chat-messages" ref={listRef} aria-live="polite">
        <div className="chat-date-label">TRỢ LÝ HỖ TRỢ AI</div>
        {messages.map((message, index) => <div key={`${index}-${message.role}`} className={`chat-message-row is-${message.role}`}>
          {message.role === "assistant" && <span className="chat-message-avatar" aria-hidden="true">W</span>}
          <p className={`chat-message${message.isError ? " is-error" : ""}`}>{message.content}</p>
        </div>)}
        {sending && <div className="chat-message-row is-assistant"><span className="chat-message-avatar" aria-hidden="true">W</span><div className="chat-typing" aria-label="AI đang trả lời"><i /><i /><i /></div></div>}
        {messages.length === 1 && <div className="chat-suggestions">{SUGGESTIONS.map((item) => <button type="button" key={item} disabled={sending} onClick={() => send(item)}>{item}</button>)}</div>}
      </div>
      <form className="chat-composer" onSubmit={(event) => { event.preventDefault(); send(); }}>
        <input ref={inputRef} value={draft} maxLength={1500} onChange={(event) => setDraft(event.target.value)} placeholder="Nhập câu hỏi của bạn..." aria-label="Tin nhắn" disabled={sending} />
        <button type="submit" aria-label="Gửi tin nhắn" disabled={sending || !draft.trim()}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m22 2-7 20-4-9-9-4 20-7ZM22 2 11 13" /></svg></button>
      </form>
      <div className="chat-footer-note">AI có thể trả lời chưa chính xác. Không gửi mật khẩu hoặc mã xác thực.</div>
    </section>}
    <button type="button" className={`chat-launcher${open ? " is-open" : ""}`} aria-expanded={open} aria-label={open ? "Đóng trợ lý AI" : "Mở trợ lý AI"} onClick={() => setOpen((value) => !value)}>
      {open ? <span aria-hidden="true">×</span> : <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l-2 2v-5.5A7.5 7.5 0 1 1 20 11.5Z"/><path d="M8 11h.01M12 11h.01M16 11h.01"/></svg>}
      {!open && <i className="chat-launcher-dot" aria-hidden="true" />}
    </button>
  </div>;
}
