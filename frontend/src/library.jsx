import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "./api.js";
import { useTitle } from "./content.jsx";
import { isPending } from "./jobs.js";

const PAGE_SIZE = 24;
const TYPE_LABELS = { image: "Ảnh", video: "Video", website: "Website" };
const TOOL_PATHS = { image: "/image", video: "/video", website: "/website" };
const STATUS_LABELS = { queued: "Đang xử lý", processing: "Đang xử lý", completed: "Hoàn tất", failed: "Thất bại", canceled: "Đã hủy" };
const STATUS_FILTERS = [
  ["completed", "Hoàn tất"], ["processing", "Đang xử lý"], ["failed", "Thất bại"], ["all", "Tất cả"],
];
const TYPE_FILTERS = [["", "Tất cả nội dung"], ["image", "Ảnh"], ["video", "Video"], ["website", "Website"]];
const WEBSITE_TYPE_LABELS = { coffee: "Cửa hàng", portfolio: "Portfolio", agency: "Doanh nghiệp", restaurant: "Nhà hàng" };
const formatDate = (value) => value ? new Date(value).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "";

function GenerationPreview({ item }) {
  if (isPending(item)) return <div className="library-preview is-pending" role="status"><span className="image-loading-spinner" aria-hidden="true" /><span>{STATUS_LABELS[item.status]}…</span></div>;
  if (item.status !== "completed") return <div className="library-preview is-failed"><strong>Không tạo được</strong><span>{item.error_message || "Đã xảy ra lỗi không xác định."}</span><small>Credit đã được hoàn lại.</small></div>;
  if (item.type === "image") {
    const [first, ...rest] = item.assets;
    return <a className="library-preview" href={first?.url} target="_blank" rel="noreferrer" title="Mở ảnh lớn">
      {first && <img src={first.url} alt={item.prompt} loading="lazy" />}
      {rest.length > 0 && <span className="library-count">+{rest.length} ảnh</span>}
    </a>;
  }
  if (item.type === "video") {
    const asset = item.assets[0];
    return <div className="library-preview library-video-preview">
      {asset ? <video src={asset.url} poster={`${asset.url}/poster`} controls controlsList="nodownload" preload="none" playsInline onError={(event) => { event.currentTarget.dataset.failed = "true"; }} /> : <span>Video không tải được.</span>}
      <span className="library-video-error" role="status">Video không tải được. Hãy thử lại sau.</span>
    </div>;
  }
  return <iframe className="library-preview library-website-frame" src={`/api/generations/${item.id}/preview`} title={`Bản xem trước: ${item.prompt}`} loading="lazy" sandbox="" />;
}

function GenerationCard({ item, onDeleted }) {
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const settings = item.settings || {};
  const details = [settings.style, settings.aspect_ratio, settings.duration && `${settings.duration} giây`, settings.language].filter(Boolean);
  const asset = item.assets?.[0];
  const retry = () => {
    if (busy || !window.confirm(`Thử lại tác phẩm này? Lần tạo mới sẽ trừ ${item.cost_credits} credit.`)) return;
    setBusy(true);
    navigate(TOOL_PATHS[item.type], { state: { prefill: { prompt: item.prompt, settings } } });
  };
  async function remove() {
    if (busy || !window.confirm("Xóa kết quả này khỏi Thư viện? Tệp sẽ bị xóa vĩnh viễn.")) return;
    setBusy(true);
    try {
      await api(`/api/generations/${item.id}`, { method: "DELETE" });
      onDeleted(item.id);
    } catch (error) {
      window.alert(error.message);
      setBusy(false);
    }
  }

  return <article className="library-card">
    <GenerationPreview item={item} />
    <div className="library-card-body">
      <div className="library-card-meta"><span className={`library-type type-${item.type}`}>{TYPE_LABELS[item.type]}</span><span className={`library-status status-${item.status}`}>{STATUS_LABELS[item.status]}</span><span className="library-date">{formatDate(item.created_at)}</span></div>
      <p className="library-prompt" title={item.prompt}>{item.prompt}</p>
      {details.length > 0 && <p className="library-details">{details.join(" · ")}</p>}
      <div className="library-actions">
        {item.status === "failed" ? <button type="button" className="library-action library-primary-action" onClick={retry} disabled={busy}>{busy ? "Đang mở…" : "Thử lại"}</button> : item.status === "completed" && item.type === "website" ? <Link className="library-action library-primary-action" to={`/website?generation=${item.id}`}>Mở website</Link> : item.status === "completed" && asset ? <a href={`${asset.url}?download=1`} download className="library-action library-primary-action">Tải về</a> : <span className="library-cost">{item.cost_credits} credit</span>}
        {!isPending(item) && <details className="library-more-menu"><summary className="library-action" aria-label="Thao tác khác">⋯</summary><div className="library-more-options">
          {item.status !== "failed" && <button type="button" disabled={busy} onClick={retry}>Tạo lại · {item.cost_credits} credit</button>}
          {item.status === "completed" && item.assets.slice(1).map((extra, index) => <a key={extra.id} href={`${extra.url}?download=1`} download>Tải xuống {index + 2}</a>)}
          <button type="button" className="is-danger" disabled={busy} onClick={remove}>Xóa</button>
        </div></details>}
      </div>
    </div>
  </article>;
}

export function LibraryPage() {
  useTitle("Thư viện");
  const [searchParams, setSearchParams] = useSearchParams();
  const statusFilter = STATUS_FILTERS.some(([value]) => value === searchParams.get("status")) ? searchParams.get("status") : "completed";
  const typeFilter = TYPE_FILTERS.some(([value]) => value === (searchParams.get("type") || "")) ? (searchParams.get("type") || "") : "";
  const search = searchParams.get("q") || "";
  const [searchValue, setSearchValue] = useState(search);
  const [items, setItems] = useState([]);
  const [nextBefore, setNextBefore] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => setSearchValue(search), [search]);
  const load = useCallback(async (before) => {
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), status: statusFilter });
    if (typeFilter) params.set("type", typeFilter);
    if (search) params.set("q", search);
    if (before) params.set("before", before);
    return api(`/api/generations?${params}`);
  }, [search, statusFilter, typeFilter]);

  useEffect(() => {
    let active = true;
    setLoading(true); setError(""); setItems([]); setNextBefore(null);
    load(null).then((page) => { if (active) { setItems(page.items); setNextBefore(page.next_before); } })
      .catch((requestError) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [load]);

  const pendingIds = items.filter(isPending).map((item) => item.id).join(",");
  useEffect(() => {
    if (!pendingIds) return undefined;
    const timer = window.setTimeout(async () => {
      const updates = await Promise.all(pendingIds.split(",").map((id) => api(`/api/generations/${id}`).catch(() => null)));
      const byId = Object.fromEntries(updates.filter(Boolean).map((item) => [item.id, item]));
      setItems((current) => current.map((item) => byId[item.id] || item));
    }, 4000);
    return () => window.clearTimeout(timer);
  }, [pendingIds, items]);

  function updateParams(values) {
    const next = new URLSearchParams(searchParams);
    Object.entries(values).forEach(([key, value]) => value ? next.set(key, value) : next.delete(key));
    setSearchParams(next);
  }
  async function loadMore() {
    if (loading || !nextBefore) return;
    setLoading(true); setError("");
    try { const page = await load(nextBefore); setItems((current) => [...current, ...page.items]); setNextBefore(page.next_before); }
    catch (requestError) { setError(requestError.message); }
    finally { setLoading(false); }
  }

  return <section className="dashboard library-page">
    <div className="admin-page-heading"><div><span className="admin-eyebrow">THƯ VIỆN CỦA TÔI</span><h1>Tác phẩm đã tạo</h1><p>Xem lại, tải về hoặc tạo lại từ các ảnh, video và website trước đây.</p></div></div>
    <form className="library-search" onSubmit={(event) => { event.preventDefault(); updateParams({ q: searchValue.trim() }); }}><label className="sr-only" htmlFor="library-search">Tìm theo mô tả</label><input id="library-search" value={searchValue} onChange={(event) => setSearchValue(event.target.value)} placeholder="Tìm theo mô tả…" /><button className="library-filter" type="submit">Tìm</button></form>
    <div className="library-filters library-type-filters" role="tablist" aria-label="Lọc theo loại nội dung">{TYPE_FILTERS.map(([value, label]) => <button key={value || "all-types"} type="button" role="tab" aria-selected={typeFilter === value} className={`library-filter${typeFilter === value ? " is-selected" : ""}`} onClick={() => updateParams({ type: value })}>{label}</button>)}</div>
    <div className="library-filters" role="tablist" aria-label="Lọc theo trạng thái">{STATUS_FILTERS.map(([value, label]) => <button key={value} type="button" role="tab" aria-selected={statusFilter === value} className={`library-filter${statusFilter === value ? " is-selected" : ""}`} onClick={() => updateParams({ status: value })}>{label}</button>)}</div>
    {error && <div className="login-error" role="alert"><p>{error}</p><button type="button" onClick={() => { setError(""); setLoading(true); load(null).then((page) => { setItems(page.items); setNextBefore(page.next_before); }).catch((e) => setError(e.message)).finally(() => setLoading(false)); }}>Thử lại</button></div>}
    {!loading && !error && items.length === 0 && <div className="library-empty"><p>{search ? "Không tìm thấy tác phẩm phù hợp." : (statusFilter && statusFilter !== "all" ? "Chưa có tác phẩm ở trạng thái này." : "Bạn chưa tạo tác phẩm nào.")}</p><Link className="btn primary" to="/dashboard">Bắt đầu sáng tạo</Link></div>}
    <div className="library-grid">{items.map((item) => <GenerationCard key={item.id} item={item} onDeleted={(id) => setItems((current) => current.filter((entry) => entry.id !== id))} />)}</div>
    {loading && <div className="library-skeleton" role="status" aria-label="Đang tải tác phẩm">{[0, 1, 2].map((item) => <div className="library-skeleton-card" key={item} aria-hidden="true"><i /><span /><span /></div>)}</div>}
    {!loading && nextBefore && <div className="library-more"><button type="button" className="library-filter" onClick={loadMore}>Xem thêm</button></div>}
  </section>;
}
