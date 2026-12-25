import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, downloadFile } from "./api.js";
import { useAuth } from "./auth-context.js";
import { useTitle } from "./content.jsx";
import { JobProgress, PromptChips, usePrefill, useToast } from "./generators.jsx";
import { useGenerationJob } from "./jobs.js";
import { ModelPicker, useModelSelection } from "./model-picker.jsx";

const SECTION_KEYS = ["about", "services", "process", "faq", "contact"];
const SECTION_LABELS = {
  about: "Giới thiệu",
  services: "Dịch vụ",
  process: "Quy trình",
  faq: "Hỏi đáp",
  contact: "Liên hệ",
};
const ITEM_LIMITS = { services: 6, process: 6, faq: 8 };
const TYPES = [["general", "spark", "Theo mô tả"], ["culture", "globe", "Văn hóa / du lịch"], ["coffee", "cup", "Cửa hàng"], ["portfolio", "window", "Portfolio"], ["agency", "building", "Doanh nghiệp"], ["restaurant", "fork", "Nhà hàng"]];
const PALETTES = [["auto", "Tự chọn"], ["sage", "Xanh lá"], ["blue", "Xanh dương"], ["rose", "Hồng"], ["amber", "Vàng"], ["terracotta", "Đất nung"], ["night", "Tối"]];
function WebsiteIcon({ name, size = 18 }) {
  const paths = {
    spark: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/><path d="m19 14 .9 2.1L22 17l-2.1.9L19 20l-.9-2.1L16 17l2.1-.9L19 14Z"/></>,
    globe: <><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.4 2.5 3.6 5.5 3.6 9S14.4 18.5 12 21c-2.4-2.5-3.6-5.5-3.6-9S9.6 5.5 12 3Z"/></>,
    cup: <><path d="M4 8h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5V8Z"/><path d="M17 10h2a2 2 0 0 1 0 4h-2M7 3v2m5-2v2m-6 16h11"/></>,
    window: <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M7 6.5h.01M10 6.5h.01"/></>,
    building: <><path d="M4 21V4l8-2 8 2v17M2 21h20M8 7h1m6 0h1M8 11h1m6 0h1M10 21v-5h4v5"/></>,
    fork: <><path d="M7 3v7m4-7v7M5 7h8m-4 3v11m8-18v7a3 3 0 0 0 3 3h1M20 3v18"/></>,
    desktop: <><rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/></>,
    mobile: <><rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/></>,
    lock: <><rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3m-4 5v2"/></>,
    sites: <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M7 6.5h.01"/></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.spark}</svg>;
}

function paletteForPrompt(prompt, type) {
  const text = `${type} ${prompt}`.toLocaleLowerCase("vi");
  if (type === "culture" || /văn hóa|di sản|dân tộc|heritage|tradition/.test(text)) return "terracotta";
  if (/đêm|night|dark|luxury|cao cấp|cinema/.test(text)) return "night";
  if (type === "coffee" || /cà phê|coffee|thiên nhiên|organic|xanh lá/.test(text)) return "sage";
  if (type === "restaurant" || /ẩm thực|nhà hàng|món ăn|food/.test(text)) return "amber";
  if (type === "portfolio" || /thời trang|nghệ thuật|fashion|art/.test(text)) return "rose";
  if (type === "agency" || /công nghệ|digital|software|technology/.test(text)) return "blue";
  const paletteChoices = ["blue", "terracotta", "night", "rose"];
  const hash = Array.from(text).reduce((sum, char) => sum + char.codePointAt(0), 0);
  return paletteChoices[hash % paletteChoices.length];
}
const TEMPLATES = [
  ["coffee", "sage", "Thương hiệu thủ công", "Cửa hàng · Ấm áp, tự nhiên"],
  ["portfolio", "blue", "Portfolio sáng tạo", "Cá nhân · Tối giản, hiện đại"],
  ["agency", "rose", "Studio kỹ thuật số", "Doanh nghiệp · Tinh tế"],
  ["restaurant", "amber", "Nhà hàng địa phương", "Ẩm thực · Gần gũi"],
];

export function slugify(value) {
  return value
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 63)
    .replace(/-+$/g, "");
}

// Websites generated before multi-section specs stored a flat JSON object.
function legacyToSpec(legacy, sample) {
  const features = Array.isArray(legacy.features) ? legacy.features : [];
  return {
    ...sample,
    brand: legacy.brand || sample.brand,
    tagline: legacy.kicker || "",
    hero: {
      title: legacy.title || sample.hero.title,
      subtitle: legacy.description || sample.hero.subtitle,
      cta: legacy.hero_cta || sample.hero.cta,
    },
    services: features.length
      ? {
        ...sample.services,
        items: features.map((title, index) => ({
          title,
          description: legacy.feature_descriptions?.[index] || title,
        })),
      }
      : sample.services,
    sections: ["about", "services", "contact"],
    hero_image: null,
  };
}

function Field({ label, value, onChange, maxLength, multiline = false, placeholder, required = true }) {
  const Tag = multiline ? "textarea" : "input";
  const invalid = required && !value.trim();
  return <label className={`site-field${invalid ? " is-invalid" : ""}`}>
    <span>{label}</span>
    <Tag
      value={value}
      maxLength={maxLength}
      placeholder={placeholder}
      rows={multiline ? 3 : undefined}
      onChange={(event) => onChange(event.target.value)}
    />
  </label>;
}

function ItemsEditor({ section, value, onChange }) {
  const isFaq = section === "faq";
  const [first, second] = isFaq ? ["question", "answer"] : ["title", "description"];
  const items = value.items;
  const update = (index, key, text) =>
    onChange({ ...value, items: items.map((item, i) => (i === index ? { ...item, [key]: text } : item)) });
  return <div className="site-items">
    {items.map((item, index) => (
      <div className="site-item" key={index}>
        <div className="site-item-head">
          <strong>{isFaq ? `Câu hỏi ${index + 1}` : `Mục ${index + 1}`}</strong>
          {items.length > 1 && (
            <button type="button" className="site-icon-button" aria-label="Xóa mục này"
              onClick={() => onChange({ ...value, items: items.filter((_, i) => i !== index) })}>✕</button>
          )}
        </div>
        <Field label={isFaq ? "Câu hỏi" : "Tiêu đề"} value={item[first]} maxLength={isFaq ? 160 : 70}
          onChange={(text) => update(index, first, text)} />
        <Field label={isFaq ? "Trả lời" : "Mô tả"} value={item[second]} maxLength={isFaq ? 500 : 280} multiline
          onChange={(text) => update(index, second, text)} />
      </div>
    ))}
    {items.length < ITEM_LIMITS[section] && (
      <button type="button" className="site-add-button"
        onClick={() => onChange({ ...value, items: [...items, { [first]: "Nội dung mới", [second]: "Mô tả ngắn." }] })}>
        ＋ Thêm {isFaq ? "câu hỏi" : "mục"}
      </button>
    )}
  </div>;
}

function SectionEditor({ sectionKey, spec, onChange }) {
  const value = spec[sectionKey];
  const set = (patch) => onChange({ ...spec, [sectionKey]: { ...value, ...patch } });
  return <>
    <Field label="Tiêu đề" value={value.title} maxLength={80} onChange={(title) => set({ title })} />
    {sectionKey === "about" && (
      <Field label="Nội dung (để trống một dòng để tách đoạn)" value={value.body} maxLength={1200} multiline
        onChange={(body) => set({ body })} />
    )}
    {ITEM_LIMITS[sectionKey] && (
      <ItemsEditor section={sectionKey} value={value} onChange={(next) => onChange({ ...spec, [sectionKey]: next })} />
    )}
    {sectionKey === "contact" && <>
      <Field label="Lời mời liên hệ" value={value.body} maxLength={400} multiline onChange={(body) => set({ body })} />
      <Field label="Nút kêu gọi" value={value.cta} maxLength={40} onChange={(cta) => set({ cta })} />
      <p className="site-hint">Thông tin liên hệ do bạn tự nhập; AI không tự tạo số điện thoại hay email.</p>
      <Field label="Email" value={value.email} maxLength={254} required={false} placeholder="hello@ten-mien.vn"
        onChange={(email) => set({ email: email.trim() })} />
      <Field label="Số điện thoại" value={value.phone} maxLength={30} required={false} placeholder="+84 ..."
        onChange={(phone) => set({ phone })} />
      <Field label="Địa chỉ" value={value.address} maxLength={200} required={false}
        onChange={(address) => set({ address })} />
    </>}
  </>;
}

function HeroImagePicker({ onPick, onClose }) {
  const [images, setImages] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api("/api/generations?type=image&limit=36")
      .then((page) => setImages(page.items
        .filter((item) => item.status === "completed")
        .flatMap((item) => item.assets.map((asset) => ({ generationId: item.id, asset, prompt: item.prompt })))))
      .catch((requestError) => setError(requestError.message));
  }, []);
  return <div className="site-picker">
    <div className="site-item-head">
      <strong>Chọn ảnh từ Thư viện</strong>
      <button type="button" className="site-icon-button" aria-label="Đóng" onClick={onClose}>✕</button>
    </div>
    {error && <p className="website-generation-error" role="alert">{error}</p>}
    {images === null && !error && <p className="site-hint">Đang tải ảnh…</p>}
    {images?.length === 0 && <p className="site-hint">Chưa có ảnh nào. <Link to="/image">Tạo ảnh mới</Link></p>}
    <div className="site-picker-grid">
      {images?.map(({ generationId, asset, prompt }) => (
        <button key={asset.id} type="button" title={prompt}
          onClick={() => onPick({ generation_id: generationId, asset_id: asset.id })}>
          <img src={asset.url} alt={prompt} loading="lazy" />
        </button>
      ))}
    </div>
  </div>;
}

function SiteEditor({ spec, onChange }) {
  const [open, setOpen] = useState("hero");
  const [picking, setPicking] = useState(false);
  const hidden = SECTION_KEYS.filter((key) => !spec.sections.includes(key));
  const ordered = [...spec.sections, ...hidden];
  const setHero = (patch) => onChange({ ...spec, hero: { ...spec.hero, ...patch } });
  const move = (key, step) => {
    const sections = [...spec.sections];
    const index = sections.indexOf(key);
    const target = index + step;
    if (target < 0 || target >= sections.length) return;
    [sections[index], sections[target]] = [sections[target], sections[index]];
    onChange({ ...spec, sections });
  };
  const toggle = (key) => onChange({
    ...spec,
    sections: spec.sections.includes(key) ? spec.sections.filter((item) => item !== key) : [...spec.sections, key],
  });
  const heroImage = spec.hero_image;

  return <div className="site-editor">
    <details className="site-section" open={open === "general"} onToggle={(event) => event.currentTarget.open && setOpen("general")}>
      <summary>Thông tin chung</summary>
      <Field label="Tên thương hiệu" value={spec.brand} maxLength={50} onChange={(brand) => onChange({ ...spec, brand })} />
      <Field label="Khẩu hiệu ngắn" value={spec.tagline} maxLength={100} required={false} onChange={(tagline) => onChange({ ...spec, tagline })} />
      <Field label="Chân trang" value={spec.footer} maxLength={200} required={false} onChange={(footer) => onChange({ ...spec, footer })} />
    </details>
    <details className="site-section" open={open === "hero"} onToggle={(event) => event.currentTarget.open && setOpen("hero")}>
      <summary>Phần mở đầu (hero)</summary>
      <Field label="Tiêu đề" value={spec.hero.title} maxLength={120} multiline onChange={(title) => setHero({ title })} />
      <Field label="Mô tả" value={spec.hero.subtitle} maxLength={280} multiline onChange={(subtitle) => setHero({ subtitle })} />
      <Field label="Nút kêu gọi" value={spec.hero.cta} maxLength={40} onChange={(cta) => setHero({ cta })} />
      <div className="site-hero-image">
        {heroImage
          ? <img src={`/api/generations/${heroImage.generation_id}/assets/${heroImage.asset_id}`} alt="Ảnh hero" />
          : <span className="site-hint">Chưa có ảnh: dùng hình trang trí theo bảng màu.</span>}
        <div className="site-row-actions">
          <button type="button" className="site-add-button" onClick={() => setPicking((value) => !value)}><WebsiteIcon name="window" /> Chọn từ Thư viện</button>
          {heroImage && <button type="button" className="site-add-button" onClick={() => onChange({ ...spec, hero_image: null })}>Bỏ ảnh</button>}
        </div>
      </div>
      {picking && <HeroImagePicker onClose={() => setPicking(false)} onPick={(image) => {
        onChange({ ...spec, hero_image: image });
        setPicking(false);
      }} />}
    </details>
    {ordered.map((key) => {
      const visible = spec.sections.includes(key);
      const index = spec.sections.indexOf(key);
      return <details key={key} className={`site-section${visible ? "" : " is-hidden"}`} open={open === key}
        onToggle={(event) => event.currentTarget.open && setOpen(key)}>
        <summary>
          <span>{SECTION_LABELS[key]}{visible ? "" : " · đang ẩn"}</span>
          <span className="site-section-tools" onClick={(event) => event.preventDefault()}>
            {visible && <>
              <button type="button" className="site-icon-button" aria-label="Đưa lên" disabled={index === 0} onClick={() => move(key, -1)}>↑</button>
              <button type="button" className="site-icon-button" aria-label="Đưa xuống" disabled={index === spec.sections.length - 1} onClick={() => move(key, 1)}>↓</button>
            </>}
            <button type="button" className="site-toggle" aria-pressed={visible} onClick={() => toggle(key)}>{visible ? "Ẩn" : "Hiện"}</button>
          </span>
        </summary>
        <SectionEditor sectionKey={key} spec={spec} onChange={onChange} />
      </details>;
    })}
  </div>;
}

function PublishPanel({ spec, theme, site, setSite, generationId, dirty, markSaved, notify }) {
  const [name, setName] = useState(spec.brand);
  const [slug, setSlug] = useState(slugify(spec.brand));
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const publicUrl = site ? `${window.location.origin}${site.public_path}` : "";

  async function run(label, action) {
    setWorking(label);
    setError("");
    try {
      await action();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setWorking("");
    }
  }

  const body = { spec, theme, generation_id: generationId || null };
  const create = () => run("create", async () => {
    const created = await api("/api/sites", { method: "POST", body: JSON.stringify({ ...body, name, slug }) });
    setSite(created);
    markSaved();
    notify("Đã lưu website. Bạn có thể xuất bản ngay.");
  });
  const saveVersion = () => run("save", async () => {
    const updated = await api(`/api/sites/${site.id}/versions`, { method: "POST", body: JSON.stringify(body) });
    setSite(updated);
    markSaved();
    notify(updated.status === "published" ? "Đã lưu và cập nhật trang đang xuất bản." : "Đã lưu phiên bản mới.");
  });
  const togglePublish = () => run("publish", async () => {
    const published = site.status !== "published";
    const updated = await api(`/api/sites/${site.id}/publish`, { method: "POST", body: JSON.stringify({ published }) });
    setSite(updated);
    notify(published ? "Website đã được xuất bản." : "Đã gỡ website khỏi internet.");
  });
  const download = () => run("download", () => (site && !dirty
    ? downloadFile(`/api/sites/${site.id}/download`, `${site.slug}.zip`)
    : downloadFile("/api/website/export", `${slugify(spec.brand) || "website"}.zip`, { spec, theme })));

  return <div className="site-publish">
    {!site ? <>
      <p className="site-hint">Lưu website để có đường dẫn riêng, lưu nhiều phiên bản và xuất bản lên internet.</p>
      <Field label="Tên website (chỉ bạn thấy)" value={name} maxLength={150} onChange={setName} />
      <label className="site-field">
        <span>Đường dẫn</span>
        <div className="site-slug">
          <span>{window.location.host}/s/</span>
          <input value={slug} maxLength={63} onChange={(event) => setSlug(slugify(event.target.value))} />
        </div>
      </label>
      <button type="button" className="generate-button website-generate-button" disabled={!!working || !name.trim() || !slug} onClick={create}>
        {working === "create" ? "Đang lưu…" : "Lưu website"}
      </button>
    </> : <>
      <div className="site-status">
        <span className={`library-status status-${site.status === "published" ? "completed" : "queued"}`}>
          {site.status === "published" ? "Đang xuất bản" : "Bản nháp"}
        </span>
        <span>Phiên bản {site.version_no}{dirty ? " · có thay đổi chưa lưu" : ""}</span>
      </div>
      <p className="site-url">
        {site.status === "published"
          ? <a href={site.public_path} target="_blank" rel="noreferrer">{publicUrl} ↗</a>
          : <span>{publicUrl}</span>}
      </p>
      <div className="site-row-actions">
        <button type="button" className="generate-button website-generate-button" disabled={!!working || !dirty} onClick={saveVersion}>
          {working === "save" ? "Đang lưu…" : "Lưu phiên bản mới"}
        </button>
        <button type="button" className="site-add-button" disabled={!!working} onClick={togglePublish}>
          {working === "publish" ? "…" : site.status === "published" ? "Gỡ xuất bản" : "Xuất bản"}
        </button>
      </div>
      {site.status === "published" && dirty && <p className="site-hint">Trang công khai chỉ cập nhật sau khi bạn lưu phiên bản mới.</p>}
    </>}
    <button type="button" className="site-add-button" disabled={!!working} onClick={download}>
      {working === "download" ? "Đang chuẩn bị…" : "↓ Tải về (.zip)"}
    </button>
    {error && <p className="website-generation-error" role="alert">{error}</p>}
    <p className="site-hint"><Link to="/sites">Quản lý tất cả website của bạn →</Link></p>
  </div>;
}

function publicSiteUrl(path) { return path ? `${window.location.host}${path}` : "Website đã xuất bản"; }

export function WebsiteBuilder() {
  const { config, user } = useAuth();
  const [toast, setToast] = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [tab, setTab] = useState("generate");
  const [prompt, setPrompt] = useState("");
  const [type, setType] = useState("general");
  const [palette, setPalette] = useState("auto");
  const [language, setLanguage] = useState("Tiếng Việt");
  const [withImage, setWithImage] = useState(true);
  const { model, setModel } = useModelSelection("website");
  const [device, setDevice] = useState("desktop");
  const [spec, setSpec] = useState(null);
  const [isSample, setIsSample] = useState(true);
  const [generationId, setGenerationId] = useState(null);
  const [site, setSite] = useState(null);
  const [savedSnapshot, setSavedSnapshot] = useState("");
  const [html, setHtml] = useState("");
  const [previewError, setPreviewError] = useState("");
  const [loadError, setLoadError] = useState("");
  const theme = { palette: palette === "auto" ? paletteForPrompt(prompt, type) : palette, style: type, language };
  const snapshot = spec ? JSON.stringify({ spec, theme }) : "";
  const dirty = Boolean(site) && snapshot !== savedSnapshot;
  const pendingSnapshot = useRef(false);

  const applyTheme = (next) => {
    if (next?.style) setType(next.style);
    if (next?.palette) setPalette(next.palette);
    if (next?.language) setLanguage(next.language);
  };

  async function loadSample(style, lang) {
    const result = await api(`/api/website/sample?style=${style}&language=${encodeURIComponent(lang)}`);
    return result.spec;
  }

  async function showGeneration(generation) {
    if (generation.prompt) setPrompt(generation.prompt);
    const settings = generation.settings || {};
    applyTheme({ style: settings.website_type, palette: settings.palette, language: settings.language });
    if (settings.with_hero_image !== undefined) setWithImage(settings.with_hero_image);
    if (settings.model) setModel(settings.model);
    const json = generation.assets?.find((asset) => asset.content_type === "application/json");
    if (generation.status !== "completed" || !json) return false;
    try {
      const data = await api(json.url);
      let nextSpec;
      if (data.version === 2) {
        nextSpec = data.spec;
        applyTheme(data.theme);
      } else {
        nextSpec = legacyToSpec(data, await loadSample(settings.website_type || "general", settings.language || "Tiếng Việt"));
      }
      const image = generation.assets.find((asset) => asset.content_type?.startsWith("image/"));
      if (image) nextSpec = { ...nextSpec, hero_image: { generation_id: generation.id, asset_id: image.id } };
      setSpec(nextSpec);
      setIsSample(false);
      setGenerationId(generation.id);
      setSite(null);
      setLoadError("");
      setTab("edit");
      return true;
    } catch (error) {
      setLoadError(error.message);
      return false;
    }
  }

  const { busy, pending, error: jobError, statusLabel, start, retry, cancel, cancelling } = useGenerationJob("website", {
    onResume: showGeneration,
    onFinish: async (generation) => {
      if (await showGeneration(generation)) {
        setToast("AI đã viết xong website. Hãy chỉnh sửa nội dung rồi lưu và xuất bản.");
      }
    },
  });
  usePrefill((source) => {
    if (source.prompt) setPrompt(source.prompt);
    const settings = source.settings || {};
    applyTheme({ style: settings.website_type, palette: settings.palette, language: settings.language });
    if (settings.model) setModel(settings.model);
    setTab("generate");
  });

  // Open from the library (?generation=) or from "Website của tôi" (?site=).
  useEffect(() => {
    const generationParam = searchParams.get("generation");
    const siteParam = searchParams.get("site");
    if (!generationParam && !siteParam) return;
    setSearchParams({}, { replace: true });
    const load = siteParam
      ? api(`/api/sites/${siteParam}`).then((saved) => {
        applyTheme(saved.theme);
        setSpec(saved.spec);
        setIsSample(false);
        setGenerationId(saved.generation_id);
        setSite(saved);
        pendingSnapshot.current = true;
        setTab("publish");
      })
      : api(`/api/generations/${generationParam}`).then(showGeneration);
    load.catch((error) => setLoadError(error.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // After loading a saved site, remember its content as the saved state.
  useEffect(() => {
    if (pendingSnapshot.current && spec) {
      pendingSnapshot.current = false;
      setSavedSnapshot(snapshot);
    }
  }, [snapshot, spec]);

  // Sample content follows the chosen type and language until AI content exists.
  useEffect(() => {
    if (!isSample) return undefined;
    let active = true;
    loadSample(type, language)
      .then((sample) => active && setSpec(sample))
      .catch((error) => active && setLoadError(error.message));
    return () => {
      active = false;
    };
  }, [isSample, type, language]);

  // Debounced server-side preview.
  useEffect(() => {
    if (!spec) return undefined;
    let active = true;
    const timer = window.setTimeout(() => {
      api("/api/website/render", { method: "POST", body: JSON.stringify({ spec, theme }) })
        .then((result) => {
          if (!active) return;
          setHtml(result.html);
          setPreviewError("");
        })
        .catch((error) => active && setPreviewError(
          error.status === 422 ? "Nội dung chưa hợp lệ: hãy điền các ô đang để trống (viền đỏ)." : error.message,
        ));
    }, 350);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot]);

  function submit(event) {
    event.preventDefault();
    if (!prompt.trim() || busy || websiteCost == null || insufficientCredits) return;
    setLoadError("");
    start("/api/website/generate", {
      prompt: prompt.trim(),
      website_type: type,
      palette,
      language,
      with_hero_image: withImage,
      model,
    });
  }

  const editSpec = (next) => {
    setSpec(next);
    setIsSample(false);
  };
  const websiteCost = config.credit_prices?.website == null || (withImage && config.credit_prices?.image_per_image == null)
    ? null
    : config.credit_prices.website + (withImage ? config.credit_prices.image_per_image : 0);
  const insufficientCredits = websiteCost != null && typeof user?.credits_balance === "number" && user.credits_balance < websiteCost;
  const creditBalanceReady = typeof user?.credits_balance === "number";
  const error = jobError || loadError;
  const tabs = [["generate", "Tạo bằng AI"], ["edit", "Chỉnh sửa"], ["publish", "Lưu & xuất bản"]];

  return <section className="website-page">
    <div className="website-heading">
      <div>
        <div className="website-eyebrow"><span className="eyebrow-dot" /> AI WEBSITE STUDIO</div>
        <h1>Ý tưởng của bạn. <span>Một website hoàn chỉnh.</span></h1>
        <p>AI viết nội dung nhiều phần, bạn chỉnh sửa, rồi tải về hoặc xuất bản với đường dẫn riêng.</p>
      </div>
      <Link className="image-history" to="/sites"><WebsiteIcon name="sites" /> Website của tôi</Link>
    </div>
    <div className="website-workspace">
      <div className="website-builder-panel">
        <div className="site-tabs" role="tablist" aria-label="Các bước tạo website">
          {tabs.map(([key, label]) => (
            <button key={key} type="button" role="tab" aria-selected={tab === key} aria-disabled={key !== "generate" && isSample}
              disabled={key !== "generate" && isSample}
              title={key !== "generate" && isSample ? "Hãy tạo website trước" : undefined}
              className={`site-tab${tab === key ? " is-selected" : ""}`} onClick={() => setTab(key)}>
              {key !== "generate" && isSample && <WebsiteIcon name="lock" size={14} />}{label}
            </button>
          ))}
        </div>
        {isSample && <p className="website-tab-hint">Hãy tạo website trước để mở khóa chỉnh sửa và lưu & xuất bản.</p>}

        {tab === "generate" && <form id="website-builder-form" onSubmit={submit}>
          <label className="field-label" htmlFor="website-prompt">Bạn muốn tạo website như thế nào?</label>
          <div className="prompt-wrap website-prompt-wrap">
            <textarea id="website-prompt" name="prompt" maxLength={600} required value={prompt}
              placeholder="Ví dụ: Website cho tiệm cà phê rang xay thủ công ở Đà Lạt, phong cách tối giản ấm áp, giới thiệu câu chuyện thương hiệu và các loại hạt..."
              onChange={(event) => setPrompt(event.target.value)} />
            <span className="prompt-count">{prompt.length} / 600</span>
          </div>
          <div className="prompt-toolbar">
            <PromptChips items={[["＋ Câu chuyện thương hiệu", "có câu chuyện thương hiệu"], ["＋ Dịch vụ nổi bật", "nêu rõ các dịch vụ nổi bật"], ["＋ Giọng văn thân thiện", "giọng văn gần gũi, thân thiện"]]}
              value={prompt} onChange={setPrompt} className="website-quick-prompts" chipClass="website-prompt-chip" />
          </div>
          <div className="form-divider" />
          <div className="field-heading"><span className="field-label">Loại website</span><span className="field-hint">Ảnh hưởng nội dung và kiểu chữ</span></div>
          <div className="website-type-options" role="group" aria-label="Chọn loại website">
            {TYPES.map(([key, icon, label]) => (
              <button key={key} type="button" className={`website-type-option${type === key ? " is-selected" : ""}`} aria-pressed={type === key} onClick={() => setType(key)}>
                <span className={`website-type-icon type-${key}`}><WebsiteIcon name={icon} size={19} /></span><span>{label}</span>
              </button>
            ))}
          </div>
          <details className="website-more-options">
            <summary>
              <span>Tùy chọn thêm</span>
              <small>
                {config.models?.website?.find((item) => item.id === model)?.name || model} · {PALETTES.find(([key]) => key === palette)?.[1] || "Tự chọn"} · {language} · Ảnh đầu trang {withImage ? "bật" : "tắt"}
              </small>
            </summary>
            <div className="website-options-content">
              <div className="website-model-row">
                <span className="field-label">Model</span>
                <ModelPicker kind="website" value={model} onChange={setModel} disabled={busy} />
              </div>
              <div className="website-style-row">
                <div><span className="field-label">Bảng màu</span>
                  <div className="website-palette-options" role="group" aria-label="Chọn bảng màu">
                    {PALETTES.map(([key, label]) => (
                      <button key={key} type="button" className={`palette-option${palette === key ? " is-selected" : ""}`} aria-label={label} aria-pressed={palette === key} onClick={() => setPalette(key)}>
                        <span className={`palette-swatch palette-${key}`} />
                      </button>
                    ))}
                  </div>
                </div>
                <label className="website-language" htmlFor="website-language"><span className="field-label">Ngôn ngữ</span>
                  <select id="website-language" value={language} onChange={(event) => setLanguage(event.target.value)}>
                    <option>Tiếng Việt</option><option>English</option>
                  </select>
                </label>
              </div>
              <label className="site-checkbox">
                <input type="checkbox" checked={withImage} onChange={(event) => setWithImage(event.target.checked)} />
                <span>Tạo ảnh đầu trang bằng AI {config.credit_prices?.image_per_image != null && <small>(+{config.credit_prices.image_per_image} credit)</small>}</span>
              </label>
            </div>
          </details>
          {websiteCost == null && <p className="website-credit-warning" role="status">Đang tải giá tạo website…</p>}
          {insufficientCredits && <p className="website-credit-warning" role="status">Bạn còn {user.credits_balance} credit, cần {websiteCost} credit. <Link to="/billing">Nạp credit</Link></p>}
          <button type="submit" className="generate-button website-generate-button" disabled={busy || !prompt.trim() || websiteCost == null || !creditBalanceReady || insufficientCredits}>
            <span aria-hidden="true">✦</span> {busy ? (statusLabel || "Đang gửi yêu cầu...") : <>Tạo website <span className="generation-cost">· {websiteCost} credit</span></>} <span className="button-arrow" aria-hidden="true">↗</span>
          </button>
          {pending && <button type="button" className="generation-cancel" disabled={cancelling} onClick={cancel}>{cancelling ? "Đang huỷ…" : "Huỷ tác vụ"}</button>}
          {busy && <p className="site-hint"><JobProgress label={statusLabel} fallback="AI đang viết nội dung..." /></p>}
          {!isSample && !busy && <p className="site-hint">Tạo lại sẽ thay nội dung đang chỉnh sửa bằng bản mới.</p>}
        </form>}

        {tab === "edit" && spec && <>
          {isSample && <p className="site-hint">Bạn đang chỉnh nội dung mẫu. Dùng tab "Tạo bằng AI" để AI viết nội dung riêng cho bạn.</p>}
          <SiteEditor spec={spec} onChange={editSpec} />
        </>}

        {tab === "publish" && spec && (
          <PublishPanel key={site?.id || "new"} spec={spec} theme={theme} site={site} setSite={setSite}
            generationId={generationId} dirty={dirty} markSaved={() => setSavedSnapshot(snapshot)} notify={setToast} />
        )}
        {error && <div className="website-generation-error" role="alert"><p>{error}</p>{jobError && <button type="button" onClick={retry}>Thử lại</button>}</div>}
      </div>

      <section className="website-preview-panel" aria-label="Xem trước website">
        <div className="website-preview-toolbar">
          <div className="website-browser-dots" aria-hidden="true"><i /><i /><i /></div>
          <div className="website-address">{site?.status === "published" ? publicSiteUrl(site.public_path) : "Bản xem trước"}</div>
          <div className="website-device-options" role="group" aria-label="Chọn thiết bị xem trước">
            {[["desktop", "Xem trên máy tính"], ["mobile", "Xem trên điện thoại"]].map(([key, label]) => (
              <button key={key} type="button" className={`device-option${device === key ? " is-selected" : ""}`} aria-label={label} aria-pressed={device === key} onClick={() => setDevice(key)}><WebsiteIcon name={key} /></button>
            ))}
          </div>
        </div>
        <div className="website-preview-wrap site-frame-wrap" data-device={device}>
          {html && <iframe className="site-frame" title="Xem trước website" srcDoc={html} sandbox="allow-same-origin" />}
          {!html && !error && <p className="site-hint">Đang dựng bản xem trước…</p>}
          {busy && <div className="website-preview-message is-loading" role="status"><span className="website-preview-spinner" />{statusLabel || "Đang tạo website…"}</div>}
          {error && <div className="website-preview-message is-error" role="alert"><strong>Chưa thể tạo bản xem trước</strong><span>{error}</span></div>}
          {previewError && <div className="website-preview-message is-error" role="alert"><strong>Lỗi xem trước</strong><span>{previewError}</span></div>}
        </div>
        <div className="website-preview-footer">
          <div className="website-preview-status"><span className="website-status-dot" />
            <span>{busy ? "Đang tạo website" : error || previewError || (isSample ? "Nội dung mẫu" : dirty ? "Có thay đổi chưa lưu" : "Bản xem trước trực tiếp")}</span>
          </div>
          <span className="website-preview-device-label">{device === "desktop" ? "Desktop" : "Mobile · 390 px"}</span>
        </div>
      </section>
    </div>
    <section className="website-inspiration-section" id="website-inspiration">
      <div className="inspiration-heading"><div><span className="inspiration-kicker">BẮT ĐẦU NHANH HƠN</span><h2>Chọn phong cách khởi đầu</h2></div><span className="inspiration-subtitle">Đổi kiểu chữ và bảng màu, giữ nguyên nội dung</span></div>
      <div className="website-inspiration-grid">
        {TEMPLATES.map(([key, color, label, detail]) => (
          <button key={key} type="button" className="website-inspiration-card" data-type={key} data-palette={color} onClick={() => { setType(key); setPalette(color); }}>
            <span className={`website-template-art template-${key}`}><i /><b /><em /></span>
            <span className="website-template-meta"><strong>{label}</strong><span>{detail}</span></span>
            <span className="inspiration-arrow" aria-hidden="true">↗</span>
          </button>
        ))}
      </div>
    </section>
    <div className={`image-toast${toast ? " is-visible" : ""}`} role="status" aria-live="polite">{toast}</div>
  </section>;
}

export function SitesPage() {
  useTitle("Website của tôi");
  const [sites, setSites] = useState(null);
  const [maxSites, setMaxSites] = useState(10);
  const [error, setError] = useState("");
  const [working, setWorking] = useState("");

  const load = () => api("/api/sites")
    .then((result) => {
      setSites(result.items);
      setMaxSites(result.max_sites);
    })
    .catch((requestError) => setError(requestError.message));
  useEffect(() => {
    load();
  }, []);

  async function act(id, action) {
    setWorking(id);
    setError("");
    try {
      await action();
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setWorking("");
    }
  }

  return <section className="dashboard library-page">
    <div className="admin-page-heading">
      <div>
        <span className="admin-eyebrow">WEBSITE CỦA TÔI</span>
        <h1>Website đã lưu</h1>
        <p>Chỉnh sửa, xuất bản, gỡ hoặc tải về website của bạn. {sites && `(${sites.length}/${maxSites})`}</p>
      </div>
      <Link className="admin-back-link" to="/website">＋ Tạo website mới</Link>
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
    {sites === null && !error && <p className="library-loading">Đang tải…</p>}
    {sites?.length === 0 && (
      <div className="library-empty">
        <p>Bạn chưa lưu website nào.</p>
        <Link className="btn primary" to="/website">Tạo website đầu tiên</Link>
      </div>
    )}
    <div className="library-grid">
      {sites?.map((site) => {
        const published = site.status === "published";
        return <article key={site.id} className="library-card">
          <div className="library-preview is-website">
            {site.hero_image
              ? <img src={`/api/generations/${site.hero_image.generation_id}/assets/${site.hero_image.asset_id}`} alt="" loading="lazy" />
              : <><WebsiteIcon name="sites" /><strong>{site.name}</strong></>}
          </div>
          <div className="library-card-body">
            <div className="library-card-meta">
              <span className={`library-status status-${published ? "completed" : "queued"}`}>{published ? "Đang xuất bản" : "Bản nháp"}</span>
              <span className="library-type type-website">v{site.version_no}</span>
              <span className="library-date">{new Date(site.updated_at).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" })}</span>
            </div>
            <p className="library-prompt"><strong>{site.name}</strong></p>
            <p className="library-details">
              {published
                ? <a className="site-card-link" href={site.public_path} target="_blank" rel="noreferrer"><span>{window.location.host}{site.public_path}</span><span className="site-card-arrow" aria-hidden="true">↗</span></a>
                : `${window.location.host}${site.public_path}`}
            </p>
            <div className="library-actions">
              <Link className="library-action" to={`/website?site=${site.id}`}>✎ Chỉnh sửa</Link>
              <button type="button" className="library-action" disabled={working === site.id}
                onClick={() => act(site.id, () => api(`/api/sites/${site.id}/publish`, { method: "POST", body: JSON.stringify({ published: !published }) }))}>
                {published ? "Gỡ" : "Xuất bản"}
              </button>
              <button type="button" className="library-action" disabled={working === site.id}
                onClick={() => act(site.id, () => downloadFile(`/api/sites/${site.id}/download`, `${site.slug}.zip`))}>↓ ZIP</button>
              <button type="button" className="library-action is-danger" disabled={working === site.id}
                onClick={() => window.confirm(`Xóa website "${site.name}"? Trang công khai sẽ ngừng hoạt động.`)
                  && act(site.id, () => api(`/api/sites/${site.id}`, { method: "DELETE" }))}>Xóa</button>
            </div>
          </div>
        </article>;
      })}
    </div>
  </section>;
}
