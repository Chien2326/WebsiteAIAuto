import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "./api.js";
import { useAuth } from "./auth-context.js";
import { useGenerationJob } from "./jobs.js";

const EXTENSIONS = { "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "video/mp4": "mp4" };
const fileExtension = (contentType) => EXTENSIONS[contentType] || "bin";

// Applies settings passed by the library's "Tạo lại" button, once.
export function usePrefill(apply) {
  const location = useLocation();
  const navigate = useNavigate();
  const applyRef = useRef(apply);
  applyRef.current = apply;
  useEffect(() => {
    const prefill = location.state?.prefill;
    if (!prefill) return;
    applyRef.current(prefill);
    navigate(`${location.pathname}${location.search}`, { replace: true, state: null });
  }, [location, navigate]);
}

export function JobProgress({ label, fallback }) {
  return <span className="job-progress">
    <span>{label || fallback}</span>
    <small>Bạn có thể rời trang này, kết quả sẽ được lưu trong Thư viện.</small>
  </span>;
}

const imageIdeas = [
  ["Bình minh trên núi", "Phong cảnh · Điện ảnh", "Ngôi nhà nhỏ bên hồ trên núi lúc bình minh, sương mờ, ánh sáng ấm áp", "inspiration-dawn"],
  ["Khu vườn mộng mơ", "Thiên nhiên · Minh họa", "Khu vườn hoa mộng mơ với những đóa hoa khổng lồ, ánh nắng xuyên qua tán lá, minh họa nghệ thuật", "inspiration-bloom"],
  ["Du hành ngân hà", "Vũ trụ · 3D", "Phi hành gia nhỏ đứng trên hành tinh tím nhìn ngắm dải ngân hà, nghệ thuật 3D siêu thực", "inspiration-orbit"],
  ["Miền biển dịu êm", "Du lịch · Tả thực", "Ngọn hải đăng trên vách đá bên bờ biển xanh, nắng chiều rực rỡ, phong cách ảnh phim", "inspiration-coast"],
];

const videoIdeas = [
  ["Phố cổ sau cơn mưa", "Đô thị · Chuyển động chậm", "Máy quay lướt qua con phố cổ sau cơn mưa, ánh đèn vàng phản chiếu trên mặt đường, chuyển động chậm, điện ảnh", "inspiration-city"],
  ["Khu rừng trong sương", "Thiên nhiên · Bay lượn", "Máy quay bay xuyên qua khu rừng xanh trong sương sớm, tia nắng xuyên qua tán cây, cảm giác kỳ ảo", "inspiration-forest"],
  ["Hoàng hôn bên biển", "Phong cảnh · Điện ảnh", "Sóng biển vỗ nhẹ vào bờ lúc hoàng hôn, máy quay tiến dần về phía mặt trời, tông màu điện ảnh", "inspiration-coast"],
  ["Trôi giữa ngân hà", "Vũ trụ · 3D", "Phi thuyền nhỏ bay chậm qua tinh vân đầy màu sắc, máy quay theo sau, không gian 3D kỳ vĩ", "inspiration-space"],
];

export function useToast() {
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (!message) return undefined;
    const timer = window.setTimeout(() => setMessage(""), 3200);
    return () => window.clearTimeout(timer);
  }, [message]);
  return [message, setMessage];
}

export function PromptChips({ items, value, onChange, className, chipClass = "prompt-chip" }) {
  return <div className={className}>
    {items.map(([label, addition]) => <button key={addition} type="button" className={chipClass} onClick={() => onChange(value.trim() ? `${value.trim()}, ${addition}` : addition)}>{label}</button>)}
  </div>;
}

function InspirationCards({ items, onSelect, video = false }) {
  return <div className={video ? "video-inspiration-grid" : "inspiration-grid"}>
    {items.map(([title, meta, prompt, art]) => <button key={title} className={video ? `video-inspiration-card ${art}` : `inspiration-card ${art}`} type="button" data-inspiration={prompt} onClick={() => onSelect(prompt)}>
      <span className={video ? "video-inspiration-art" : "inspiration-art"} aria-hidden="true"><i /><b /><em /></span>
      <span className={video ? "video-inspiration-meta" : "inspiration-meta"}><strong>{title}</strong><span>{meta}</span></span>
      <span className="inspiration-arrow" aria-hidden="true">↗</span>
    </button>)}
  </div>;
}

export function ImageGenerator() {
  const [prompt, setPrompt] = useState("");
  const [style, setStyle] = useState("Điện ảnh");
  const [ratio, setRatio] = useState("1:1");
  const [quantity, setQuantity] = useState("1");
  const [toast, setToast] = useToast();
  const { config } = useAuth();
  const applySettings = (source) => {
    if (source.prompt) setPrompt(source.prompt);
    const settings = source.settings || {};
    if (settings.style) setStyle(settings.style);
    if (settings.aspect_ratio) setRatio(settings.aspect_ratio);
    if (settings.quantity) setQuantity(String(settings.quantity));
  };
  usePrefill(applySettings);
  const { job, busy, error: generationError, statusLabel, start } = useGenerationJob("image", {
    onResume: applySettings,
    onFinish: (generation) => {
      if (generation.status !== "completed") return;
      const requested = generation.settings?.quantity ?? generation.assets.length;
      setToast(generation.assets.length < requested
        ? `Đã tạo ${generation.assets.length}/${requested} ảnh. Credit cho ảnh lỗi đã được hoàn lại.`
        : `Tạo ảnh thành công (−${generation.cost_credits} credit). Ảnh đã được lưu vào Thư viện.`);
    },
  });
  const generating = busy;
  const generatedImages = job?.status === "completed" ? job.assets : [];
  const imageCost = (config.credit_prices?.image_per_image ?? 1) * Number(quantity);
  const styles = [["Điện ảnh", "swatch-cinema"], ["Minh họa", "swatch-illustration"], ["Tả thực", "swatch-realistic"], ["3D", "swatch-3d"]];
  const ratios = [["1:1", "ratio-square"], ["16:9", "ratio-landscape"], ["9:16", "ratio-portrait"]];

  function submit(event) {
    event.preventDefault();
    if (!prompt.trim() || busy) return;
    start("/api/image/generate", {
      prompt: prompt.trim(),
      style,
      aspect_ratio: ratio,
      quantity: Number(quantity),
    });
  }

  return <section className="image-page">
    <div className="image-heading"><div><div className="image-eyebrow"><span className="eyebrow-dot" /> STUDIO SÁNG TẠO AI</div><h1>Biến ý tưởng thành <span>hình ảnh.</span></h1><p>Mô tả điều bạn tưởng tượng. Để AI giúp bạn tạo nên điều khác biệt.</p></div><a className="image-history" href="#inspiration"><span aria-hidden="true">◷</span> Ý tưởng nổi bật</a></div>
    <div className="generator-layout">
      <form className="generator-panel" id="image-generator-form" onSubmit={submit}>
        <div className="panel-title"><div className="panel-icon" aria-hidden="true">✳</div><div><h2>Mô tả hình ảnh</h2><p>Hãy viết càng cụ thể, kết quả càng đúng ý.</p></div></div>
        <label className="field-label" htmlFor="image-prompt">Ý tưởng của bạn</label>
        <div className="prompt-wrap"><textarea id="image-prompt" name="prompt" maxLength={500} placeholder="Ví dụ: Một ngôi nhà nhỏ nằm giữa cánh đồng hoa dưới bầu trời đầy sao, phong cách minh họa điện ảnh..." required value={prompt} onChange={(event) => setPrompt(event.target.value)} /><span className="prompt-count">{prompt.length} / 500</span></div>
        <PromptChips items={[["☀ Ánh hoàng hôn", "ánh sáng hoàng hôn"], ["▧ Điện ảnh", "phong cách điện ảnh"], ["✧ Tinh xảo", "chi tiết tinh xảo"]]} value={prompt} onChange={setPrompt} className="suggestion-row" />
        <div className="form-divider" />
        <div className="field-heading"><span className="field-label">Phong cách</span><span className="field-hint">Chọn một phong cách</span></div>
        <div className="style-options" role="group" aria-label="Chọn phong cách hình ảnh">{styles.map(([label, swatch]) => <button key={label} type="button" className={`style-option${style === label ? " is-selected" : ""}`} aria-pressed={style === label} onClick={() => setStyle(label)}><span className={`style-swatch ${swatch}`} aria-hidden="true" /><span>{label}</span></button>)}</div>
        <div className="form-divider" />
        <div className="settings-grid">
          <div><div className="field-heading"><span className="field-label">Tỷ lệ khung hình</span></div><div className="ratio-options" role="group" aria-label="Chọn tỷ lệ khung hình">{ratios.map(([label, icon]) => <button key={label} type="button" className={`ratio-option${ratio === label ? " is-selected" : ""}`} aria-pressed={ratio === label} onClick={() => setRatio(label)}><span className={icon} /> {label}</button>)}</div></div>
          <label className="quantity-field" htmlFor="image-quantity"><span className="field-label">Số lượng</span><select id="image-quantity" value={quantity} onChange={(event) => setQuantity(event.target.value)}>{[1, 2, 3, 4].map((number) => <option key={number} value={number}>{number} ảnh</option>)}</select></label>
        </div>
        <button type="submit" className="generate-button" disabled={generating}><span aria-hidden="true">✦</span> {generating ? (statusLabel || "Đang gửi yêu cầu...") : <>Tạo hình ảnh <span className="generation-cost">· {imageCost} credit</span></>} <span className="button-arrow" aria-hidden="true">↗</span></button>
        {generationError && <p className="image-generation-error" role="alert">{generationError}</p>}
        <p className="generation-note"><span aria-hidden="true">✧</span> Tác phẩm của bạn bắt đầu từ một ý tưởng.</p>
      </form>
      <section className="preview-panel" aria-label="Xem trước hình ảnh">
        <div className="preview-topline"><span><span className="live-dot" /> KHUNG XEM TRƯỚC</span><button type="button" className="preview-menu" aria-label="Tùy chọn xem trước">•••</button></div>
        <div className={`artwork${generatedImages.length ? " has-generated-images" : ""}`} id="artwork-preview" data-ratio={ratio} aria-label="Khung xem trước ảnh">
          {generatedImages.length ? <div className="generated-image-grid" data-count={generatedImages.length}>
            {generatedImages.map((image, index) => {
              const imageUrl = image.url;
              return <figure className="generated-image" key={image.id}>
                <img src={imageUrl} alt={`${job.prompt} - ảnh ${index + 1}`} />
                <a className="image-download" href={imageUrl} download={`webai-image-${index + 1}.${fileExtension(image.content_type)}`}>↓ Tải ảnh</a>
              </figure>;
            })}
          </div> : generating ? <div className="image-loading" role="status"><span className="image-loading-spinner" /> <JobProgress label={statusLabel} fallback="Đang tạo hình ảnh..." /></div> : <div className="artwork-placeholder"><div className="artwork-sky" /><div className="artwork-sun" /><div className="artwork-stars" /><div className="artwork-mountain mountain-back" /><div className="artwork-mountain mountain-front" /><div className="artwork-water" /><div className="artwork-reflection" /><div className="artwork-caption"><span>GỢI Ý SÁNG TẠO</span><strong>{prompt.trim() ? prompt.slice(0, 42) : "Một chiều thật dịu dàng"}</strong></div><div className="artwork-grain" /></div>}
        </div>
        <div className="preview-caption-row"><div className="preview-caption-icon" aria-hidden="true">✦</div><div><strong>{generatedImages.length ? "Ảnh đã tạo" : "Không gian sáng tạo của bạn"}</strong><p>{generatedImages.length ? "Nhấn tải ảnh để lưu về thiết bị." : "Điều kỳ diệu sẽ xuất hiện ngay tại đây."}</p></div><span className="preview-ratio">{ratio}</span></div>
      </section>
    </div>
    <section className="inspiration-section" id="inspiration"><div className="inspiration-heading"><div><span className="inspiration-kicker">MỞ LỐI SÁNG TẠO</span><h2>Bắt đầu từ một cảm hứng</h2></div><span className="inspiration-subtitle">Chạm vào một ý tưởng để khám phá</span></div><InspirationCards items={imageIdeas} onSelect={setPrompt} /></section>
    <div className={`image-toast${toast ? " is-visible" : ""}`} role="status" aria-live="polite">{toast}</div>
  </section>;
}

export function VideoGenerator() {
  const [prompt, setPrompt] = useState("");
  const [style, setStyle] = useState("Điện ảnh");
  const [ratio, setRatio] = useState("16:9");
  const [duration, setDuration] = useState(5);
  const [elapsed, setElapsed] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [toast, setToast] = useToast();
  const { config } = useAuth();
  const applySettings = (source) => {
    if (source.prompt) setPrompt(source.prompt);
    const settings = source.settings || {};
    if (settings.style) setStyle(settings.style);
    if (settings.aspect_ratio) setRatio(settings.aspect_ratio);
    if (settings.duration) setDuration(Number(settings.duration));
  };
  usePrefill(applySettings);
  const { job, busy, error: generationError, statusLabel, start } = useGenerationJob("video", {
    pollMs: 4000,
    onResume: applySettings,
    onFinish: (generation) => {
      if (generation.status === "completed") {
        setToast(`Tạo video thành công (−${generation.cost_credits} credit). Video đã được lưu vào Thư viện.`);
      }
    },
  });
  const generating = busy;
  const videoUrl = job?.status === "completed" ? job.assets[0]?.url || "" : "";
  const videoCost = (config.credit_prices?.video_per_second ?? 2) * duration;

  function submit(event) {
    event.preventDefault();
    if (!prompt.trim() || busy) return;
    setPlaying(false);
    setElapsed(0);
    start("/api/video/generate", {
      prompt: prompt.trim(),
      style,
      aspect_ratio: ratio,
      duration,
    });
  }
  useEffect(() => {
    if (!playing || videoUrl) return undefined;
    const timer = window.setInterval(() => setElapsed((time) => {
      if (time + 0.1 >= duration) {
        setPlaying(false);
        return 0;
      }
      return Math.round((time + 0.1) * 10) / 10;
    }), 100);
    return () => window.clearInterval(timer);
  }, [playing, duration, videoUrl]);
  const togglePlay = () => {
    if (elapsed >= duration) setElapsed(0);
    setPlaying((current) => !current);
  };
  const formatTime = (time) => `0:${String(Math.floor(time)).padStart(2, "0")}`;

  return <section className="video-page">
    <div className="video-heading"><div><div className="video-eyebrow"><span className="eyebrow-dot" /> AI VIDEO STUDIO</div><h1>Kể câu chuyện của bạn <span>bằng chuyển động.</span></h1><p>Mô tả khung cảnh bạn hình dung. AI sẽ giúp ý tưởng chuyển mình thành video.</p></div><a className="image-history" href="#video-inspiration"><span aria-hidden="true">✧</span> Khám phá ý tưởng</a></div>
    <div className="video-workspace">
      <form className="video-generator-panel" id="video-generator-form" onSubmit={submit}>
        <div className="panel-title"><div className="panel-icon video-panel-icon" aria-hidden="true">▶</div><div><h2>Tạo video mới</h2><p>Mô tả cảnh quay, chuyển động và cảm xúc bạn muốn.</p></div></div>
        <label className="field-label" htmlFor="video-prompt">Ý tưởng video</label>
        <div className="prompt-wrap video-prompt-wrap"><textarea id="video-prompt" name="prompt" maxLength={500} placeholder="Ví dụ: Máy quay lướt chậm qua con phố cổ sau cơn mưa, đèn lồng phản chiếu trên mặt đường, không khí yên bình..." required value={prompt} onChange={(event) => setPrompt(event.target.value)} /><span className="prompt-count">{prompt.length} / 500</span></div>
        <PromptChips items={[["↗ Máy quay chậm", "chuyển động máy quay chậm"], ["✦ Ánh sáng điện ảnh", "ánh sáng điện ảnh"], ["〰 Chuyển động mượt", "chuyển động mượt mà"]]} value={prompt} onChange={setPrompt} className="suggestion-row" chipClass="video-prompt-chip" />
        <div className="form-divider" /><div className="field-heading"><span className="field-label">Phong cách video</span><span className="field-hint">Chọn phong cách hình ảnh</span></div>
        <div className="video-style-options" role="group" aria-label="Chọn phong cách video">{[["Điện ảnh", "◒", "video-swatch-cinema"], ["Tả thực", "◉", "video-swatch-real"], ["Hoạt hình", "✿", "video-swatch-animation"], ["3D", "◇", "video-swatch-3d"]].map(([label, icon, swatch]) => <button key={label} type="button" className={`video-style-option${style === label ? " is-selected" : ""}`} aria-pressed={style === label} onClick={() => setStyle(label)}><span className={`video-style-swatch ${swatch}`} aria-hidden="true">{icon}</span><span>{label}</span></button>)}</div>
        <div className="form-divider" /><div className="video-settings-grid">
          <div><span className="field-label">Tỷ lệ khung hình</span><div className="ratio-options video-ratio-options" role="group" aria-label="Chọn tỷ lệ khung hình video">{[["16:9", "ratio-landscape"], ["9:16", "ratio-portrait"], ["1:1", "ratio-square"]].map(([label, icon]) => <button key={label} type="button" className={`video-ratio-option${ratio === label ? " is-selected" : ""}`} aria-pressed={ratio === label} onClick={() => setRatio(label)}><span className={icon} /> {label}</button>)}</div></div>
          <label className="quantity-field" htmlFor="video-duration"><span className="field-label">Thời lượng</span><select id="video-duration" value={duration} onChange={(event) => { setDuration(Number(event.target.value)); setElapsed(0); setPlaying(false); }}><option value={5}>5 giây</option><option value={10}>10 giây</option></select></label>
        </div>
        <button type="submit" className="generate-button video-generate-button" disabled={generating}><span aria-hidden="true">✦</span> {generating ? (statusLabel || "Đang gửi yêu cầu...") : <>Tạo video <span className="generation-cost">· {videoCost} credit</span></>} <span className="button-arrow" aria-hidden="true">↗</span></button>
        {generationError && <p className="video-generation-error" role="alert">{generationError}</p>}
        <p className="generation-note"><span aria-hidden="true">✧</span> Một câu chuyện mới sắp bắt đầu.</p>
      </form>
      <section className="video-preview-panel" aria-label="Xem trước video">
        <div className="video-preview-topline"><span><span className="live-dot" /> BẢN XEM TRƯỚC</span><span className="preview-quality">PREVIEW · {ratio}</span></div>
        <div className={`video-stage${playing ? " is-playing" : ""}`} id="video-stage" data-ratio={ratio} aria-label="Khung cảnh bờ biển lúc hoàng hôn">
          {videoUrl ? <><video className="generated-video" src={videoUrl} controls playsInline aria-label="Video do Pollinations tạo" /><a className="video-download" href={videoUrl} download="webai-video.mp4">↓ Tải video</a></> : generating ? <div className="video-generation-loading" role="status"><span className="video-generation-spinner" /> <JobProgress label={statusLabel} fallback="Đang tạo video, vui lòng đợi..." /></div> : <>
          <div className="video-scene-sky" /><div className="video-scene-sun" /><div className="video-scene-cloud cloud-one" /><div className="video-scene-cloud cloud-two" /><div className="video-scene-cliff" /><div className="video-scene-sea" /><div className="video-scene-wave wave-one" /><div className="video-scene-wave wave-two" /><div className="video-scene-light" /><div className="video-scene-grain" />
          <div className="video-scene-copy"><span>KHUNG CẢNH GỢI Ý</span><strong>{prompt.trim() ? prompt.slice(0, 42) : "Nơi ngày khép lại thật êm"}</strong></div>
          <div className="video-play-overlay"><button className="video-play-button" type="button" aria-label={playing ? "Tạm dừng xem trước" : "Phát xem trước"} aria-pressed={playing} onClick={togglePlay}>{playing ? "Ⅱ" : "▶"}</button></div>
          <div className="video-controls"><button className="video-control-play" type="button" aria-label={playing ? "Tạm dừng xem trước" : "Phát xem trước"} onClick={togglePlay}>{playing ? "Ⅱ" : "▶"}</button><span className="video-time">{formatTime(elapsed)} / {formatTime(duration)}</span><input className="video-timeline" type="range" min="0" max={duration} step="0.1" value={elapsed} aria-label="Tiến trình xem trước" onChange={(event) => setElapsed(Number(event.target.value))} /><span className="video-control-mark" aria-hidden="true">⌗</span><button className="video-control-fullscreen" type="button" aria-label="Phóng to xem trước" onClick={(event) => event.currentTarget.closest(".video-stage")?.requestFullscreen?.()}>⛶</button></div>
          </>}
        </div>
        <div className="video-preview-caption"><div className="preview-caption-icon video-caption-icon" aria-hidden="true">▶</div><div><strong>{videoUrl ? "Video đã tạo" : "Khung hình xem trước"}</strong><p>{videoUrl ? "Video đã sẵn sàng để phát và tải xuống." : "Nhấn phát để xem chuyển động minh họa."}</p></div><span className="preview-ratio">{ratio}</span></div>
      </section>
    </div>
    <section className="video-inspiration-section" id="video-inspiration"><div className="inspiration-heading"><div><span className="inspiration-kicker">MỖI CÂU CHUYỆN BẮT ĐẦU TỪ ĐÂY</span><h2>Gợi ý cho thước phim tiếp theo</h2></div><span className="inspiration-subtitle">Chọn một ý tưởng để đưa vào khung mô tả</span></div><InspirationCards items={videoIdeas} onSelect={setPrompt} video /></section>
    <div className={`image-toast${toast ? " is-visible" : ""}`} role="status" aria-live="polite">{toast}</div>
  </section>;
}
