import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "./api.js";
import { isPending } from "./jobs.js";

const PAGE_SIZE = 24;
const FILTERS = [
  ["", "Tất cả"],
  ["image", "Ảnh"],
  ["video", "Video"],
  ["website", "Website"],
];
const TYPE_LABELS = { image: "Ảnh", video: "Video", website: "Website" };
const TOOL_PATHS = { image: "/image", video: "/video", website: "/website" };
const STATUS_LABELS = {
  queued: "Đang xếp hàng",
  processing: "Đang tạo",
  completed: "Hoàn tất",
  failed: "Thất bại",
  canceled: "Đã hủy",
};
const WEBSITE_TYPE_LABELS = {
  coffee: "Cửa hàng",
  portfolio: "Portfolio",
  agency: "Doanh nghiệp",
  restaurant: "Nhà hàng",
};

const formatDate = (value) =>
  value ? new Date(value).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "";

function GenerationPreview({ item }) {
  if (isPending(item)) {
    return <div className="library-preview is-pending" role="status">
      <span className="image-loading-spinner" aria-hidden="true" />
      <span>{STATUS_LABELS[item.status]}…</span>
    </div>;
  }
  if (item.status !== "completed") {
    return <div className="library-preview is-failed">
      <strong>Không tạo được</strong>
      <span>{item.error_message || "Đã xảy ra lỗi."}</span>
      <small>Credit đã được hoàn lại.</small>
    </div>;
  }
  if (item.type === "image") {
    const [first, ...rest] = item.assets;
    return <a className="library-preview" href={first?.url} target="_blank" rel="noreferrer" title="Mở ảnh gốc">
      {first && <img src={first.url} alt={item.prompt} loading="lazy" />}
      {rest.length > 0 && <span className="library-count">+{rest.length} ảnh</span>}
    </a>;
  }
  if (item.type === "video") {
    return <div className="library-preview">
      {item.assets[0] && <video src={item.assets[0].url} controls preload="metadata" playsInline />}
    </div>;
  }
  return <Link className="library-preview is-website" to={`/website?generation=${item.id}`}>
    <span aria-hidden="true">⌘</span>
    <strong>{WEBSITE_TYPE_LABELS[item.settings?.website_type] || "Website"}</strong>
    <small>Mở trong trình tạo website</small>
  </Link>;
}

function GenerationCard({ item, onDeleted }) {
  const [deleting, setDeleting] = useState(false);
  const navigate = useNavigate();
  const settings = item.settings || {};
  const details = [
    settings.style,
    settings.aspect_ratio,
    settings.duration && `${settings.duration} giây`,
    settings.language,
  ].filter(Boolean);

  return <article className="library-card">
    <GenerationPreview item={item} />
    <div className="library-card-body">
      <div className="library-card-meta">
        <span className={`library-type type-${item.type}`}>{TYPE_LABELS[item.type]}</span>
        <span className={`library-status status-${item.status}`}>{STATUS_LABELS[item.status]}</span>
        <span className="library-date">{formatDate(item.created_at)}</span>
      </div>
      <p className="library-prompt" title={item.prompt}>{item.prompt}</p>
      {details.length > 0 && <p className="library-details">{details.join(" · ")}</p>}
      <div className="library-actions">
        <span className="library-cost">{item.status === "failed" ? "0" : item.cost_credits} credit</span>
        {item.status === "completed" && item.type !== "website" && item.assets.map((asset, index) => (
          <a key={asset.id} href={asset.url} download className="library-action">
            ↓ {item.assets.length > 1 ? `Tải ${index + 1}` : "Tải về"}
          </a>
        ))}
        <button
          type="button"
          className="library-action"
          onClick={() => navigate(TOOL_PATHS[item.type], { state: { prefill: { prompt: item.prompt, settings } } })}
        >
          ↻ Tạo lại
        </button>
        {!isPending(item) && (
          <button
            type="button"
            className="library-action is-danger"
            disabled={deleting}
            onClick={async () => {
              if (!window.confirm("Xóa kết quả này khỏi Thư viện? Tệp sẽ bị xóa vĩnh viễn.")) return;
              setDeleting(true);
              try {
                await api(`/api/generations/${item.id}`, { method: "DELETE" });
                onDeleted(item.id);
              } catch (error) {
                window.alert(error.message);
                setDeleting(false);
              }
            }}
          >
            Xóa
          </button>
        )}
      </div>
    </div>
  </article>;
}

export function LibraryPage() {
  const [filter, setFilter] = useState("");
  const [items, setItems] = useState([]);
  const [nextBefore, setNextBefore] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async (type, before) => {
    const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
    if (type) params.set("type", type);
    if (before) params.set("before", before);
    return api(`/api/generations?${params}`);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setItems([]);
    load(filter, null)
      .then((page) => {
        if (!active) return;
        setItems(page.items);
        setNextBefore(page.next_before);
      })
      .catch((requestError) => active && setError(requestError.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [filter, load]);

  // Refresh items that are still being generated.
  const pendingIds = items.filter(isPending).map((item) => item.id).join(",");
  useEffect(() => {
    if (!pendingIds) return undefined;
    const timer = window.setTimeout(async () => {
      const updates = await Promise.all(
        pendingIds.split(",").map((id) => api(`/api/generations/${id}`).catch(() => null)),
      );
      const byId = Object.fromEntries(updates.filter(Boolean).map((item) => [item.id, item]));
      setItems((current) => current.map((item) => byId[item.id] || item));
    }, 4000);
    return () => window.clearTimeout(timer);
  }, [pendingIds, items]);

  async function loadMore() {
    setLoading(true);
    try {
      const page = await load(filter, nextBefore);
      setItems((current) => [...current, ...page.items]);
      setNextBefore(page.next_before);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  return <section className="dashboard library-page">
    <div className="admin-page-heading">
      <div>
        <span className="admin-eyebrow">THƯ VIỆN CỦA TÔI</span>
        <h1>Tác phẩm đã tạo</h1>
        <p>Xem lại, tải về hoặc tạo lại từ các ảnh, video và website trước đây.</p>
      </div>
    </div>
    <div className="library-filters" role="tablist" aria-label="Lọc theo loại">
      {FILTERS.map(([value, label]) => (
        <button
          key={value || "all"}
          type="button"
          role="tab"
          aria-selected={filter === value}
          className={`library-filter${filter === value ? " is-selected" : ""}`}
          onClick={() => setFilter(value)}
        >
          {label}
        </button>
      ))}
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
    {!loading && !error && items.length === 0 && (
      <div className="library-empty">
        <p>Chưa có tác phẩm nào{filter ? ` loại ${TYPE_LABELS[filter].toLowerCase()}` : ""}.</p>
        <Link className="btn primary" to={TOOL_PATHS[filter] || "/dashboard"}>Bắt đầu sáng tạo</Link>
      </div>
    )}
    <div className="library-grid">
      {items.map((item) => <GenerationCard key={item.id} item={item} onDeleted={(id) => setItems((current) => current.filter((entry) => entry.id !== id))} />)}
    </div>
    {loading && <p className="library-loading">Đang tải…</p>}
    {!loading && nextBefore && (
      <div className="library-more">
        <button type="button" className="library-filter" onClick={loadMore}>Xem thêm</button>
      </div>
    )}
  </section>;
}
