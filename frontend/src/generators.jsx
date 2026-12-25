import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "./auth-context.js";
import { api } from "./api.js";
import { useTitle } from "./content.jsx";
import { useGenerationJob } from "./jobs.js";
import { ModelPicker, useModelSelection } from "./model-picker.jsx";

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
  ["Bình minh trên núi", "Phong cảnh · Điện ảnh", "Ngôi nhà nhỏ bên hồ trên núi lúc bình minh, sương mờ, ánh sáng ấm áp", "inspiration-dawn", "Điện ảnh", "16:9"],
  ["Khu vườn mộng mơ", "Thiên nhiên · Minh họa", "Khu vườn hoa mộng mơ với những đóa hoa khổng lồ, ánh nắng xuyên qua tán lá, minh họa nghệ thuật", "inspiration-bloom", "Minh họa", "1:1"],
  ["Du hành ngân hà", "Vũ trụ · 3D", "Phi hành gia nhỏ đứng trên hành tinh tím nhìn ngắm dải ngân hà, nghệ thuật 3D siêu thực", "inspiration-orbit", "3D", "9:16"],
  ["Miền biển dịu êm", "Du lịch · Tả thực", "Ngọn hải đăng trên vách đá bên bờ biển xanh, nắng chiều rực rỡ, phong cách ảnh phim", "inspiration-coast", "Tả thực", "16:9"],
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
    {items.map(([title, meta, prompt, art, style, ratio]) => <button key={title} className={video ? `video-inspiration-card ${art}` : `inspiration-card ${art}`} type="button" data-inspiration={prompt} onClick={() => onSelect(prompt, style, ratio)}>
      <span className={video ? "video-inspiration-art" : "inspiration-art"} aria-hidden="true"><i /><b /><em /></span>
      <span className={video ? "video-inspiration-meta" : "inspiration-meta"}><strong>{title}</strong><span>{meta}</span></span>
      <span className="inspiration-arrow" aria-hidden="true">↗</span>
    </button>)}
  </div>;
}

export function ImageGenerator() {
  useTitle("Tạo hình ảnh");
  const promptRef = useRef(null);
  const [prompt, setPrompt] = useState("");
  const [style, setStyle] = useState("Điện ảnh");
  const [ratio, setRatio] = useState("1:1");
  const [quantity, setQuantity] = useState("1");
  const { model, setModel } = useModelSelection("image");
  const [toast, setToast] = useToast();
  const { config, user } = useAuth();
  const applySettings = (source) => {
    if (source.prompt) setPrompt(source.prompt.normalize("NFC"));
    const settings = source.settings || {};
    if (settings.style) setStyle(settings.style);
    if (settings.aspect_ratio) setRatio(settings.aspect_ratio);
    if (settings.quantity) setQuantity(String(settings.quantity));
    if (settings.model) setModel(settings.model);
  };
  usePrefill(applySettings);
  const { job, busy, pending, error: generationError, statusLabel, start, retry, cancel, cancelling } = useGenerationJob("image", {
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
  const resultSettings = job?.settings || {};
  const resultMatchesForm = job?.prompt === prompt.trim()
    && resultSettings.style === style
    && resultSettings.aspect_ratio === ratio
    && Number(resultSettings.quantity) === Number(quantity)
    && resultSettings.model === model;
  const generatedImages = job?.status === "completed" && resultMatchesForm ? job.assets : [];
  const imageCostPerImage = config.credit_prices?.image_by_model?.[model];
  const imageCost = imageCostPerImage == null ? null : imageCostPerImage * Number(quantity);
  const insufficientCredits = imageCost != null && typeof user?.credits_balance === "number" && user.credits_balance < imageCost;
  const styles = [["Điện ảnh", "swatch-cinema"], ["Minh họa", "swatch-illustration"], ["Tả thực", "swatch-realistic"], ["3D", "swatch-3d"]];
  const ratios = [["1:1", "ratio-square"], ["16:9", "ratio-landscape"], ["9:16", "ratio-portrait"]];

  function submit(event) {
    event.preventDefault();
    if (!prompt.trim() || busy || imageCost == null || insufficientCredits) return;
    start("/api/image/generate", {
      prompt: prompt.trim().normalize("NFC"),
      style,
      aspect_ratio: ratio,
      quantity: Number(quantity),
      model,
    });
  }

  return <section className="image-page">
    <div className="image-heading"><div><div className="image-eyebrow"><span className="eyebrow-dot" /> STUDIO SÁNG TẠO AI</div><h1>Biến ý tưởng thành <span>hình ảnh.</span></h1><p>Mô tả điều bạn tưởng tượng. Để AI giúp bạn tạo nên điều khác biệt.</p></div><a className="image-history" href="#inspiration"><span aria-hidden="true">◷</span> Ý tưởng nổi bật</a></div>
    <div className="generator-layout">
      <form className="generator-panel" id="image-generator-form" onSubmit={submit}>
        <div className="panel-title"><div className="panel-icon" aria-hidden="true">✳</div><div><h2>Mô tả hình ảnh</h2><p>Hãy viết càng cụ thể, kết quả càng đúng ý.</p></div></div>
        <label className="field-label" htmlFor="image-prompt">Ý tưởng của bạn</label>
        <div className="prompt-wrap"><textarea ref={promptRef} id="image-prompt" name="prompt" maxLength={500} placeholder="Ví dụ: Một ngôi nhà nhỏ nằm giữa cánh đồng hoa dưới bầu trời đầy sao, phong cách minh họa điện ảnh..." required value={prompt} onChange={(event) => setPrompt(event.target.value.normalize("NFC"))} /><span className="prompt-count">{prompt.length} / 500</span></div>
        <div className="prompt-toolbar">
          <PromptChips items={[["☀ Ánh hoàng hôn", "ánh sáng hoàng hôn"], ["▧ Điện ảnh", "phong cách điện ảnh"], ["✧ Tinh xảo", "chi tiết tinh xảo"]]} value={prompt} onChange={setPrompt} className="suggestion-row" />
          <ModelPicker kind="image" value={model} onChange={setModel} disabled={generating} />
        </div>
        <div className="form-divider" />
        <div className="field-heading"><span className="field-label">Phong cách</span><span className="field-hint">Chọn một phong cách</span></div>
        <div className="style-options" role="group" aria-label="Chọn phong cách hình ảnh">{styles.map(([label, swatch]) => <button key={label} type="button" className={`style-option${style === label ? " is-selected" : ""}`} aria-pressed={style === label} onClick={() => setStyle(label)}><span className={`style-swatch ${swatch}`} aria-hidden="true" /><span>{label}</span></button>)}</div>
        <div className="form-divider" />
        <div className="settings-grid">
          <div><div className="field-heading"><span className="field-label">Tỷ lệ khung hình</span></div><div className="ratio-options" role="group" aria-label="Chọn tỷ lệ khung hình">{ratios.map(([label, icon]) => <button key={label} type="button" className={`ratio-option${ratio === label ? " is-selected" : ""}`} aria-pressed={ratio === label} onClick={() => setRatio(label)}><span className={icon} /> {label}</button>)}</div></div>
          <label className="quantity-field" htmlFor="image-quantity"><span className="field-label">Số lượng</span><select id="image-quantity" value={quantity} onChange={(event) => setQuantity(event.target.value)}>{[1, 2, 3, 4].map((number) => <option key={number} value={number}>{number} ảnh</option>)}</select></label>
        </div>
        <button type="submit" className="generate-button" disabled={!prompt.trim() || generating || imageCost == null || insufficientCredits}><span aria-hidden="true">✦</span> {generating ? (statusLabel || "Đang gửi yêu cầu...") : <>Tạo hình ảnh <span className="generation-cost">· {imageCost == null ? "Đang tải giá" : `${imageCost} credit`}</span></>} <span className="button-arrow" aria-hidden="true">↗</span></button>
        {insufficientCredits && <div className="image-credit-warning" role="status">Bạn còn {user.credits_balance} credit, cần {imageCost} credit cho lựa chọn này. <Link to="/billing">Nạp credit</Link></div>}
        {pending && <button type="button" className="generation-cancel" disabled={cancelling} onClick={cancel}>{cancelling ? "Đang huỷ…" : "Huỷ tác vụ"}</button>}
        {generationError && <div className="image-generation-error" role="alert"><p>{generationError}</p><button type="button" onClick={retry}>Thử lại</button></div>}
        <p className="generation-note"><span aria-hidden="true">✧</span> Tác phẩm của bạn bắt đầu từ một ý tưởng.</p>
      </form>
      <section className="preview-panel" aria-label="Xem trước hình ảnh">
        <div className="preview-topline"><span><span className="live-dot" /> KHUNG XEM TRƯỚC</span>{generatedImages.length > 0 && <button type="button" className="preview-menu" aria-label="Tùy chọn xem trước">•••</button>}</div>
        <div className={`artwork${generatedImages.length ? " has-generated-images" : ""}`} id="artwork-preview" data-ratio={ratio} aria-label="Khung xem trước ảnh">
          {generatedImages.length ? <div className="generated-image-grid" data-count={generatedImages.length}>
            {generatedImages.map((image, index) => {
              const imageUrl = image.url;
              return <figure className="generated-image" key={image.id}>
                <img src={imageUrl} alt={`${job.prompt} - ảnh ${index + 1}`} />
                <a className="image-download" href={`/api/generations/${job.id}/assets/${image.id}?download=1`} download={`WebAutoC9-image-${index + 1}.${fileExtension(image.content_type)}`}>↓ Tải ảnh</a>
              </figure>;
            })}
          </div> : generating ? <div className="image-loading" role="status"><span className="image-loading-spinner" /> <JobProgress label={statusLabel} fallback="Đang tạo hình ảnh..." /></div> : <div className="artwork-placeholder"><div className="artwork-sky" /><div className="artwork-sun" /><div className="artwork-stars" /><div className="artwork-mountain mountain-back" /><div className="artwork-mountain mountain-front" /><div className="artwork-water" /><div className="artwork-reflection" /><div className="artwork-caption"><span>ẢNH MINH HỌA</span><strong>{prompt.trim() ? prompt.slice(0, 42).normalize("NFC") : "Một chiều thật dịu dàng".normalize("NFC")}</strong></div><div className="artwork-grain" /></div>}
        </div>
        {generatedImages.length > 0 && <div className="image-preview-actions"><a className="library-action" href={`${generatedImages[0].url}?download=1`} download>Tải về</a><button type="button" className="library-action" disabled={generating} onClick={retry}>Tạo lại</button></div>}
        {generationError && <div className="image-preview-error" role="alert"><p>{generationError}</p>{generationError.toLowerCase().includes("credit") && <Link to="/billing">Nạp credit</Link>}</div>}
        <div className="preview-caption-row"><div className="preview-caption-icon" aria-hidden="true">✦</div><div><strong>{generatedImages.length ? "Ảnh đã tạo" : "Không gian sáng tạo của bạn"}</strong><p>{generatedImages.length ? "Nhấn tải ảnh để lưu về thiết bị." : "Điều kỳ diệu sẽ xuất hiện ngay tại đây."}</p></div><span className="preview-ratio">{ratio}</span></div>
      </section>
    </div>
    <section className="inspiration-section" id="inspiration"><div className="inspiration-heading"><div><span className="inspiration-kicker">MỞ LỐI SÁNG TẠO</span><h2>Bắt đầu từ một cảm hứng</h2></div><span className="inspiration-subtitle">Chạm vào một ý tưởng để khám phá</span></div><InspirationCards items={imageIdeas} onSelect={(idea, ideaStyle, ideaRatio) => { setPrompt(idea.normalize("NFC")); if (ideaStyle) setStyle(ideaStyle); if (ideaRatio) setRatio(ideaRatio); promptRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }); promptRef.current?.focus({ preventScroll: true }); }} /></section>
    <div className={`image-toast${toast ? " is-visible" : ""}`} role="status" aria-live="polite">{toast}</div>
  </section>;
}

const videoIdeas = [
  ["Thành phố lúc lên đèn", "Đô thị · 16:9", "Một chuyến đi chậm qua con phố ven sông khi thành phố vừa lên đèn, phản chiếu ánh sáng trên mặt đường sau mưa", "inspiration-city", "", "16:9"],
  ["Rừng sương buổi sớm", "Thiên nhiên · 9:16", "Máy quay lướt nhẹ qua khu rừng phủ sương lúc bình minh, tia nắng xuyên qua tán cây, chuyển động êm dịu", "inspiration-forest", "", "9:16"],
  ["Sóng biển mùa hè", "Du lịch · 16:9", "Những con sóng xanh chạm bờ cát dưới nắng chiều, máy quay trượt ngang theo đường nước, không khí thư thái", "inspiration-coast", "", "16:9"],
  ["Trạm không gian", "Khoa học viễn tưởng · 1:1", "Một trạm không gian lặng lẽ trôi giữa những vì sao, máy quay tiến gần cửa sổ phát sáng, phong cách điện ảnh", "inspiration-space", "", "1:1"],
];
export function VideoGenerator() {
 useTitle("Tạo video");
 const promptRef=useRef(null), submitLock=useRef(false);
 const [prompt,setPrompt]=useState(""), [inputError,setInputError]=useState(""), [ratio,setRatio]=useState("16:9"), [duration,setDuration]=useState(5), [audioEnabled,setAudioEnabled]=useState(true), [audioStyle,setAudioStyle]=useState("auto"), [voiceLanguage,setVoiceLanguage]=useState("vi"), [voiceStyle,setVoiceStyle]=useState("female_warm"), [narration,setNarration]=useState("");
 const [toast,setToast]=useToast(), {model,setModel}=useModelSelection("video"), {config,user}=useAuth();
 const [providerReadiness,setProviderReadiness]=useState(null);
 useEffect(()=>{if(!model){setProviderReadiness({ready:false,message:"Chưa có model video đang bật."});return undefined;}let active=true;setProviderReadiness(null);api(`/api/video/readiness?model=${encodeURIComponent(model)}`).then(result=>{if(active)setProviderReadiness(result);}).catch(error=>{if(active)setProviderReadiness({ready:false,message:error.message||"Chưa kiểm tra được nhà cung cấp video."});});return()=>{active=false;};},[model]);
 const audioSupported=model==="pixverse-v7/text-to-video";
 const applySettings=(source)=>{const settings=source.settings||{}; if(source.prompt)setPrompt(source.prompt.normalize("NFC")); if(settings.model)setModel(settings.model); if(settings.aspect_ratio)setRatio(settings.aspect_ratio); if(settings.duration)setDuration(Number(settings.duration)); if(typeof settings.audio_enabled==="boolean")setAudioEnabled(settings.audio_enabled); if(settings.audio_style)setAudioStyle(settings.audio_style); if(settings.voice_language)setVoiceLanguage(settings.voice_language); if(settings.voice_style)setVoiceStyle(settings.voice_style); if(typeof settings.narration==="string")setNarration(settings.narration);};
 usePrefill(applySettings);
 const {job,busy,pending,error:generationError,statusLabel,start,cancel,cancelling}=useGenerationJob("video",{pollMs:4000,onResume:applySettings,onFinish:g=>{if(g.status==="completed")setToast(`Tạo video thành công (−${g.cost_credits} credit). Video đã được lưu vào Thư viện.`);}});
 const videoUrl=job?.status==="completed"?job.assets[0]?.url||"": "", videoCost=config.credit_prices?.video_per_video, insufficientCredits=videoCost!=null&&typeof user?.credits_balance==="number"&&user.credits_balance<videoCost;
 async function createVideo(cleanPrompt=prompt.trim()){if(submitLock.current||busy||!cleanPrompt||videoCost==null||insufficientCredits)return;if(!providerReadiness?.ready){setInputError(providerReadiness?.message||"?ang ki?m tra nh? cung c?p video. Vui l?ng th? l?i sau.");return;}submitLock.current=true;setInputError("");try{await start("/api/video/generate",{prompt:cleanPrompt,model,aspect_ratio:ratio,duration,audio_enabled:audioEnabled,audio_style:audioStyle,voice_language:voiceLanguage,voice_style:voiceStyle,narration});}finally{submitLock.current=false;}}
 function submit(e){e.preventDefault();if(!prompt.trim()){setInputError("Nhập mô tả video trước khi bắt đầu.");return;}createVideo();}
 function selectIdea(text,_style,ideaRatio){setPrompt(text.normalize("NFC"));if(ideaRatio)setRatio(ideaRatio);promptRef.current?.scrollIntoView({behavior:"smooth",block:"center"});promptRef.current?.focus({preventScroll:true});}
 const errorMessage=inputError||generationError;
 return <section className="video-page">
  <div className="video-heading"><div><div className="video-eyebrow"><span className="eyebrow-dot"/> VIDEO STUDIO · AI</div><h1>Tạo video từ <span>ý tưởng.</span></h1><p>Biến mô tả của bạn thành một đoạn phim ngắn.</p></div><a className="image-history" href="#video-inspiration">✧ Gợi ý</a></div>
  <div className="video-workspace">
   <form className="video-generator-panel" onSubmit={submit}>
    <div className="panel-title"><div className="panel-icon video-panel-icon">▶</div><div><h2>Tạo video từ mô tả</h2><p>Mô tả cảnh, chuyển động và phong cách bạn muốn.</p></div></div>
    <label className="field-label" htmlFor="video-prompt">Mô tả video</label><div className="prompt-wrap video-prompt-wrap"><textarea ref={promptRef} id="video-prompt" maxLength={2000} placeholder="Ví dụ: Một chiếc xe cổ chạy dọc con đường ven biển lúc hoàng hôn..." value={prompt} disabled={busy} onChange={e=>{setPrompt(e.target.value);setInputError("");}}/><span className="prompt-count">{prompt.length} / 2000</span></div>
    <div className="prompt-toolbar"><ModelPicker kind="video" value={model} onChange={setModel} disabled={busy} hideProviderNames/></div>{providerReadiness && <p className={`video-provider-readiness${providerReadiness.ready ? " is-ready" : " is-unavailable"}`} role="status">{providerReadiness.message}</p>}{providerReadiness===null&&<p className="video-provider-readiness" role="status">{"\u0110ang ki\u1ec3m tra k\u1ebft n\u1ed1i nh\u00e0 cung c\u1ea5p\u2026"}</p>}<div className="form-divider"/>
    <div className="video-settings-grid video-ai-settings"><div><span className="field-label">Tỷ lệ khung hình</span><div className="ratio-options video-ratio-options">{[["16:9","ratio-landscape"],["9:16","ratio-portrait"],["1:1","ratio-square"]].map(([v,icon])=><button key={v} type="button" className={`video-ratio-option${ratio===v?" is-selected":""}`} aria-pressed={ratio===v} disabled={busy} onClick={()=>setRatio(v)}><span className={icon}/>{v}</button>)}</div></div><label className="quantity-field" htmlFor="video-duration"><span className="field-label">Thời lượng</span><select id="video-duration" value={duration} disabled={busy} onChange={e=>setDuration(Number(e.target.value))}>{[4,5,6,7,8,9,10,11,12].map(v=><option key={v} value={v}>{v} giây</option>)}</select></label></div>
    <section className="video-audio-settings"><div className="video-audio-heading"><span className="field-label">Âm thanh video</span><button type="button" className={`video-audio-toggle${audioEnabled?" is-enabled":""}`} role="switch" aria-checked={audioEnabled} disabled={busy} onClick={()=>setAudioEnabled(v=>!v)}><span/>{audioEnabled?"Bật":"Tắt"}</button></div>{audioSupported&&<details className="video-audio-advanced"><summary>Thiết lập âm thanh nâng cao</summary><label className="video-audio-field" htmlFor="video-audio-style"><span className="field-label">Kiểu âm thanh</span><select id="video-audio-style" value={audioStyle} onChange={e=>setAudioStyle(e.target.value)}><option value="auto">Tự chọn theo nội dung</option><option value="music">Nhạc nền</option><option value="ambient">Âm thanh môi trường</option><option value="voiceover">Giọng đọc</option><option value="music_voiceover">Nhạc nền và giọng đọc</option></select></label>{(audioStyle==="voiceover"||audioStyle==="music_voiceover")&&<div className="video-voice-settings"><label className="video-audio-field">Ngôn ngữ giọng đọc<select value={voiceLanguage} onChange={e=>setVoiceLanguage(e.target.value)}><option value="vi">Tiếng Việt</option><option value="en">English</option></select></label><label className="video-audio-field">Chất giọng<select value={voiceStyle} onChange={e=>setVoiceStyle(e.target.value)}><option value="female_warm">Nữ, ấm áp</option><option value="female_bright">Nữ, tươi sáng</option><option value="male_deep">Nam, trầm ấm</option><option value="male_natural">Nam, tự nhiên</option><option value="neutral">Trung tính</option></select></label><label className="video-audio-field">Lời thoại<textarea value={narration} onChange={e=>setNarration(e.target.value)}/></label></div>}</details>}</section>
    {insufficientCredits&&<div className="video-credit-warning">Bạn còn {user.credits_balance} credit, cần {videoCost} credit. <Link to="/billing">Nạp credit</Link></div>}
    {videoCost==null&&<p className="video-audio-hint">Đang tải giá tạo video…</p>}
    {errorMessage&&<div className="video-generation-error" role="alert"><p>{errorMessage}</p>{generationError&&!busy&&!errorMessage.toLowerCase().includes("credit")&&<button type="button" onClick={()=>createVideo()}>Thử lại</button>}</div>}
    <button type="submit" className="generate-button video-generate-button" disabled={busy||!prompt.trim()||insufficientCredits||videoCost==null||!providerReadiness?.ready}><span>✦</span>{busy?(statusLabel||"Đang chờ tạo video…"):<>Tạo video AI {videoCost!=null&&<span className="generation-cost">· {videoCost} credit</span>}</>}<span className="button-arrow">↗</span></button>
    {pending&&<button type="button" className="generation-cancel" disabled={cancelling} onClick={cancel}>{cancelling?"Đang huỷ…":"Huỷ tác vụ"}</button>}
    <p className="generation-note">Video 720p · 4–12 giây. Credit được hoàn lại nếu tạo không thành công.</p>
   </form>
   <section className="video-preview-panel" aria-label="Xem trước video"><div className="video-preview-topline"><span>VIDEO MP4</span><span className="preview-quality">{duration} giây · {ratio}</span></div>
    <div className={`video-stage${videoUrl?" is-complete":""}`} data-ratio={ratio}>{videoUrl?<video className="generated-video" src={videoUrl} controls playsInline aria-label="Video MP4 đã tạo"/>:busy?<div className="video-generation-loading" role="status"><span className="video-generation-spinner"/><JobProgress label={statusLabel} fallback="Đang tạo video…"/></div>:generationError?<div className="video-preview-error" role="alert"><strong>Không tạo được video</strong><span>{generationError}</span><button type="button" onClick={()=>createVideo()} disabled={insufficientCredits||videoCost==null}>Thử lại</button></div>:<div className="video-ai-placeholder"><span>ẢNH MINH HỌA</span><strong>{prompt.trim()||"Mô tả ý tưởng video của bạn"}</strong></div>}</div>
    {videoUrl&&<div className="video-preview-actions"><a className="video-download" href={`/api/generations/${job.id}/assets/${job.assets[0].id}?download=1`} download="C9Studio-video.mp4">↓ Tải video</a><button type="button" className="video-download" disabled={busy||insufficientCredits||videoCost==null} onClick={()=>createVideo()}>Tạo lại</button></div>}
    <div className="video-preview-caption"><div className="preview-caption-icon video-caption-icon">▶</div><div><strong>{videoUrl?"Video đã tạo":pending?"Tác vụ đang chạy":"Video của bạn"}</strong><p>{videoUrl?"Video MP4 đã sẵn sàng để phát và tải xuống.":pending?"Bạn có thể rời trang; trạng thái sẽ được khôi phục khi quay lại.":"Mô tả cảnh, hành động và chuyển động camera."}</p></div><span className="preview-ratio">{ratio}</span></div>
   </section>
  </div>
  <section className="video-inspiration" id="video-inspiration"><div className="video-inspiration-heading"><h2>Gợi ý mô tả</h2><p>Chọn một ý tưởng để điền vào biểu mẫu.</p></div><InspirationCards items={videoIdeas} video onSelect={selectIdea}/></section>
  <div className={`image-toast${toast?" is-visible":""}`} role="status">{toast}</div>
 </section>;
}
