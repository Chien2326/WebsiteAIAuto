import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "./api.js";

const WELCOME = "Xin chào! Mình là trợ lý C9Studio. Bạn cần hỗ trợ tạo ảnh, video, website hay tài khoản?";
const SUGGESTIONS = [
  "Tạo video bị lỗi thì sao?",
  "Credit có được hoàn lại không?",
  "Tôi muốn mua credit",
  "Cách xem sản phẩm đã tạo?",
];
const MAX_MESSAGE_LENGTH = 1500;

function AssistantText({ text }) {
  const parts = [];
  const links = /\[([^\]]+)\]\(([^)]+)\)/g;
  let previous = 0;
  for (const match of text.matchAll(links)) {
    if (match.index > previous) parts.push(text.slice(previous, match.index));
    const href = match[2];
    if (href.startsWith("/") && !href.startsWith("//")) {
      parts.push(<Link className="chat-link-button" key={`${match.index}-${href}`} to={href}>{match[1]}</Link>);
    } else if (/^https:\/\//i.test(href)) {
      parts.push(<a className="chat-link-button" key={`${match.index}-${href}`} href={href} target="_blank" rel="noreferrer noopener">{match[1]}</a>);
    } else {
      parts.push(match[0]);
    }
    previous = match.index + match[0].length;
  }
  if (previous < text.length) parts.push(text.slice(previous));
  return <>{parts}</>;
}

function BrandMark({ className = "" }) {
  return <svg className={className} viewBox="0 0 48 48" aria-hidden="true">
    <path d="M24 4.5 42 14.75v18.5L24 43.5 6 33.25v-18.5L24 4.5Z" fill="none" stroke="currentColor" strokeWidth="3" strokeLinejoin="round" />
    <path d="M21.2 17.2h-4.6l-3.1 3.1v7.4l3.1 3.1h4.6M27 17.2h4.4l3 3v7.6l-3 3H27l-3-3v-7.6l3-3Zm-3 3h10.4" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
  </svg>;
}

export function ChatWidget({ className = "" }) {
  const [open, setOpen] = useState(false);
  const [minimized, setMinimized] = useState(false);
  const [ready, setReady] = useState(false);
  const [messages, setMessages] = useState([{ role: "assistant", content: WELCOME }]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const listRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
    inputRef.current?.focus();
  }, [open, messages, sending]);

  async function send(text = draft, appendUser = true) {
    const content = text.trim();
    if (!content || sending) return;
    const history = messages.filter((message) => !message.isError);
    const nextMessages = appendUser ? [...history, { role: "user", content }] : history;
    if (appendUser) setMessages(nextMessages);
    setDraft("");
    setSending(true);
    try {
      const result = await api("/api/chat", {
        method: "POST",
        body: JSON.stringify({ messages: nextMessages.slice(-12) }),
      });
      setReady(true);
      setMessages((current) => [...current.filter((message) => !message.isError), { role: "assistant", content: result.reply }]);
    } catch {
      setMessages((current) => [...current.filter((message) => !message.isError), {
        role: "assistant",
        content: "Hiện chưa thể kết nối với trợ lý. Bạn có thể thử lại hoặc chuyển tới trang Liên hệ để được hỗ trợ trực tiếp.",
        isError: true,
        retryText: content,
      }]);
    } finally {
      setSending(false);
    }
  }

  function resetChat() {
    if (sending) return;
    setMessages([{ role: "assistant", content: WELCOME }]);
    setDraft("");
  }

  function toggleLauncher() {
    if (minimized) {
      setMinimized(false);
      setOpen(true);
      return;
    }
    setOpen((value) => !value);
  }

  return <div className={`chat-widget ${className}${minimized ? " is-minimized" : ""}`.trim()}>
    {open && !minimized && <section className="chat-panel" aria-label="Trò chuyện với trợ lý AI">
      <header className="chat-header">
        <span className="chat-bot-avatar"><BrandMark /></span>
        <div><strong>Trợ lý C9Studio</strong>{ready && <small><i /> Đang sẵn sàng hỗ trợ</small>}</div>
        <button type="button" className="chat-new-button" onClick={resetChat} disabled={sending} aria-label="Cuộc trò chuyện mới" title="Cuộc trò chuyện mới">↻</button>
        <button type="button" className="chat-minimize-button" onClick={() => { setOpen(false); setMinimized(true); }} aria-label="Thu nhỏ" title="Thu nhỏ">−</button>
        <button type="button" className="chat-close-button" onClick={() => { setOpen(false); setMinimized(false); }} aria-label="Đóng" title="Đóng">×</button>
      </header>
      <div className="chat-messages" ref={listRef} aria-live="polite">
        <div className="chat-date-label">TRỢ LÝ HỖ TRỢ AI</div>
        {messages.map((message, index) => <div key={`${index}-${message.role}`} className={`chat-message-row is-${message.role}`}>
          {message.role === "assistant" && <span className="chat-message-avatar"><BrandMark /></span>}
          <div className={`chat-message${message.isError ? " is-error" : ""}`}>
            <div className="chat-message-text">{message.role === "assistant" && !message.isError ? <AssistantText text={message.content} /> : message.content}</div>
            {message.isError && <button type="button" className="chat-retry-button" disabled={sending} onClick={() => send(message.retryText, false)}>Thử lại</button>}
          </div>
        </div>)}
        {sending && <div className="chat-message-row is-assistant"><span className="chat-message-avatar"><BrandMark /></span><div className="chat-typing" aria-label="Đang trả lời…"><i /><i /><i /><span>Đang trả lời…</span></div></div>}
        {messages.length === 1 && <div className="chat-suggestions">{SUGGESTIONS.map((item) => <button type="button" key={item} disabled={sending} onClick={() => send(item)}>{item}</button>)}</div>}
      </div>
      <form className="chat-composer" onSubmit={(event) => { event.preventDefault(); send(); }}>
        <label className="chat-input-wrap"><span className="sr-only">Tin nhắn</span><textarea ref={inputRef} value={draft} maxLength={MAX_MESSAGE_LENGTH} rows={2} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(); } }} placeholder="Nhập câu hỏi của bạn…" aria-label="Tin nhắn" disabled={sending} /><small aria-live="polite">{draft.length}/{MAX_MESSAGE_LENGTH}</small></label>
        <button type="submit" aria-label="Gửi" title="Gửi" disabled={sending || !draft.trim()}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m22 2-7 20-4-9-9-4 20-7ZM22 2 11 13" /></svg></button>
      </form>
      <div className="chat-footer-note">AI có thể trả lời chưa chính xác. Không gửi mật khẩu hoặc mã xác thực. Cần người hỗ trợ? <Link to="/contact">Liên hệ</Link>.</div>
    </section>}
    <button type="button" className={`chat-launcher${open && !minimized ? " is-open" : ""}${minimized ? " is-dot" : ""}`} aria-expanded={open && !minimized} aria-label={minimized ? "Mở lại cuộc trò chuyện" : open ? "Thu gọn khung chat" : "Mở trò chuyện"} title={minimized ? "Mở lại cuộc trò chuyện" : open ? "Thu gọn khung chat" : "Mở trò chuyện"} onClick={toggleLauncher}>
      {minimized ? <i aria-hidden="true" /> : open ? <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg> : <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l-2 2v-5.5A7.5 7.5 0 1 1 20 11.5Z" /><path d="M8 11h.01M12 11h.01M16 11h.01" /></svg>}
    </button>
  </div>;
}
