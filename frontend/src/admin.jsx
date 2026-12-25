import { useCallback, useEffect, useRef, useState } from "react";
import { Link, NavLink, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "./api.js";
import { useAuth } from "./auth-context.js";
import { PostBody, useTitle } from "./content.jsx";
import { slugify } from "./website-builder.jsx";

const vnd = (value) => `${Number(value).toLocaleString("vi-VN")}đ`;
const formatDate = (value) =>
  value ? new Date(value).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "—";
const TYPE_LABELS = { image: "Ảnh", video: "Video", website: "Website" };
const PAYMENT_STATUS = {
  pending: ["Chờ", "queued"],
  succeeded: ["Thành công", "completed"],
  failed: ["Thất bại", "failed"],
  canceled: ["Đã hủy", "failed"],
  refunded: ["Hoàn tiền", "failed"],
};
const GENERATION_STATUS_LABELS = {
  completed: "Hoàn tất",
  failed: "Thất bại",
  queued: "Đang xử lý",
  processing: "Đang xử lý",
  canceled: "Đã hủy",
};

function AdminPager({ page, total, pageSize, onPage }) {
  const pages = Math.max(1, Math.ceil((total || 0) / pageSize));
  if (pages <= 1) return null;
  return <div className="admin-pager">
    <button type="button" className="library-filter" disabled={page === 0} onClick={() => onPage(page - 1)}>← Trước</button>
    <span>Trang {page + 1}/{pages} · {total} mục</span>
    <button type="button" className="library-filter" disabled={page + 1 >= pages} onClick={() => onPage(page + 1)}>Sau →</button>
  </div>;
}

function GenerationPromptModal({ item, onClose, onUnpublished }) {
  const [detail, setDetail] = useState(null);
  const [detailError, setDetailError] = useState("");
  const [unpublishReason, setUnpublishReason] = useState("");
  const [unpublishError, setUnpublishError] = useState("");
  const [unpublishing, setUnpublishing] = useState(false);
  useEffect(() => {
    const closeOnEscape = (event) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);
  useEffect(() => {
    if (item.status !== "failed") {
      setDetail(null);
      setDetailError("");
      return;
    }
    let active = true;
    setDetail(null);
    setDetailError("");
    api(`/api/admin/generations/${item.id}/error`)
      .then((value) => { if (active) setDetail(value); })
      .catch((requestError) => { if (active) setDetailError(requestError.message); });
    return () => { active = false; };
  }, [item.id, item.status, item.error_code]);
  async function unpublishWebsite(event) {
    event.preventDefault();
    const reason = unpublishReason.trim();
    if (!reason || !item.website?.id) return;
    if (!window.confirm(`Gỡ xuất bản website “${item.website.slug}”? Người dùng sẽ không thể tự xuất bản lại.`)) return;
    setUnpublishing(true); setUnpublishError("");
    try {
      await api(`/api/admin/websites/${item.website.id}/unpublish`, { method: "POST", body: JSON.stringify({ reason }) });
      onUnpublished();
    } catch (error) { setUnpublishError(error.message); } finally { setUnpublishing(false); }
  }
  return <div className="admin-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="admin-modal admin-prompt-modal" role="dialog" aria-modal="true" aria-labelledby="generation-prompt-title">
      <button type="button" className="admin-modal-close" aria-label="Đóng" onClick={onClose}>×</button>
      <span className="admin-modal-eyebrow">PROMPT NGƯỜI DÙNG</span>
      <h2 id="generation-prompt-title">Nội dung yêu cầu</h2>
      <div className="admin-prompt-meta">
        <span><small>Người dùng</small><strong>{item.email}</strong></span>
        <span><small>Thời gian</small><strong>{formatDate(item.created_at)}</strong></span>
        <span><small>Mô hình</small><strong>{item.model || "—"}</strong></span>
        <span><small>Trạng thái</small><strong>{GENERATION_STATUS_LABELS[item.status] || "Đang xử lý"}</strong></span>
        <span><small>Thời gian xử lý</small><strong>{item.duration_seconds == null ? (item.status === "queued" ? "Chưa bắt đầu" : "Không rõ") : `${item.duration_seconds} giây`}</strong></span>
        <span><small>Mã lỗi</small><strong>{item.error_code || "—"}</strong></span>
        <span><small>Request ID</small><strong>{item.request_id || detail?.request_id || "—"}</strong></span>
      </div>
      {item.type === "video" && item.video_url ? <video className="admin-generation-detail-video" src={item.video_url} controls preload="metadata" aria-label={`Video kết quả ${item.model || ""}`} /> : item.thumbnail_url && <img className="admin-generation-detail-image" src={item.thumbnail_url} alt={`Ảnh kết quả ${item.model || ""}`} />}
      {item.type === "video" && <div className="admin-prompt-meta admin-video-detail-meta">
        <span><small>Thời lượng video</small><strong>{item.video_duration_seconds ? `${item.video_duration_seconds} giây` : "Không rõ"}</strong></span>
        <span><small>Tỷ lệ</small><strong>{item.aspect_ratio || "Không rõ"}</strong></span>
      </div>}
      {item.type === "website" && item.status === "completed" && <div className="admin-website-preview-wrap">
        <h3>Bản xem trước website</h3>
        <iframe className="admin-website-preview" src={`/api/admin/generations/${item.id}/preview`} title={`Bản xem trước ${item.prompt || "website"}`} sandbox="" loading="lazy" />
        {item.website?.public_url && <p><a href={item.website.public_url} target="_blank" rel="noreferrer">Mở website đã xuất bản ↗</a></p>}
      </div>}
      {item.website && <div className="admin-website-publish-state">
        <strong>Xuất bản: {item.website.status === "published" ? "Đang công khai" : item.website.status === "suspended" ? "Đã gỡ bởi quản trị viên" : item.website.status === "unpublished" ? "Đã gỡ" : "Bản nháp"}</strong>
        {item.website.admin_unpublished_at && <span>Gỡ lúc {formatDate(item.website.admin_unpublished_at)} · Lý do: {item.website.admin_unpublish_reason}</span>}
      </div>}
      {item.type === "website" && item.website?.status === "published" && <form className="admin-website-unpublish" onSubmit={unpublishWebsite}>
        <label>Lý do gỡ xuất bản<textarea required maxLength={1000} value={unpublishReason} onChange={(event) => setUnpublishReason(event.target.value)} /></label>
        <button className="admin-danger-button" disabled={unpublishing || !unpublishReason.trim()}>{unpublishing ? "Đang gỡ…" : "Gỡ xuất bản"}</button>
      </form>}
      {unpublishError && <p className="login-error" role="alert">{unpublishError}</p>}
      <pre className="admin-prompt-full">{item.prompt || "Không có nội dung prompt."}</pre>
      {item.error && <div className="admin-prompt-error"><strong>Lỗi xử lý</strong><p>{item.error}</p></div>}
      {detail && <div className="admin-error-detail">
        <strong>Chi tiết lỗi nội bộ</strong>
        <dl>
          <dt>Thông báo lỗi thật</dt><dd>{detail.real_message || "—"}</dd>
          <dt>Stack trace</dt><dd><pre>{detail.stack_trace || "Không có stack trace."}</pre></dd>
          <dt>Dữ liệu đầu vào đã loại bỏ thông tin nhạy cảm</dt><dd><pre>{JSON.stringify(detail.input_data || {}, null, 2)}</pre></dd>
        </dl>
      </div>}
      {detailError && <p className="login-error" role="alert">{detailError}</p>}
    </section>
  </div>;
}

function AdminShell({ title, eyebrow, children, className = "", backTo = "", backLabel = "Quay lại", parentCrumb = null, subtitle = "", isSubpage = false }) {
  useTitle(title ? `Quản trị · ${title}` : "Quản trị");
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [openContactCount, setOpenContactCount] = useState(0);
  const accountMenuRef = useRef(null);
  const navigation = [
    ["QUẢN LÝ CHUNG", [["/admin", "Tổng quan", "▦"], ["/admin/users", "Người dùng", "♙"], ["/admin/plans", "Gói dịch vụ & thanh toán", "◇"], ["/admin/payments", "Giao dịch", "▤"]]],
    ["QUẢN LÝ AI", [["/admin/images", "Quản lý hình ảnh", "▧"], ["/admin/videos", "Quản lý video", "▷"], ["/admin/websites", "Quản lý website", "⌘"], ["/admin/models", "Mô hình AI & API", "◎"], ["/admin/credits", "Sổ credit", "◈"]]],
    ["NỘI DUNG & HỆ THỐNG", [["/admin/posts", "Bài viết", "✎"], ["/admin/contacts", "Liên hệ", "✉"], ["/admin/settings", "Cài đặt hệ thống", "⚙"], ["/admin/activity", "Nhật ký hoạt động", "☷"]]],
  ];

  async function handleLogout() {
    try {
      await logout();
      navigate("/");
    } catch (error) {
      window.alert(error.message);
    }
  }

  useEffect(() => {
    if (!accountMenuOpen) return undefined;
    const closeMenu = (event) => {
      if (event.type === "keydown" && event.key === "Escape") setAccountMenuOpen(false);
      if (event.type === "pointerdown" && !accountMenuRef.current?.contains(event.target)) setAccountMenuOpen(false);
    };
    document.addEventListener("pointerdown", closeMenu);
    document.addEventListener("keydown", closeMenu);
    return () => {
      document.removeEventListener("pointerdown", closeMenu);
      document.removeEventListener("keydown", closeMenu);
    };
  }, [accountMenuOpen]);

  useEffect(() => {
    if (!mobileNavOpen) return undefined;
    const closeOnEscape = (event) => {
      if (event.key === "Escape") setMobileNavOpen(false);
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [mobileNavOpen]);

  useEffect(() => {
    let active = true;
    const refreshContacts = () => api("/api/admin/contacts/open-count")
      .then((result) => { if (active) setOpenContactCount(result.count || 0); })
      .catch(() => {});
    refreshContacts();
    window.addEventListener("admin-contacts-updated", refreshContacts);
    return () => {
      active = false;
      window.removeEventListener("admin-contacts-updated", refreshContacts);
    };
  }, []);

  return <div className={`admin-layout${mobileNavOpen ? " is-nav-open" : ""}`}>
    <button className="admin-nav-scrim" type="button" aria-label="Đóng menu quản trị" onClick={() => setMobileNavOpen(false)} />
    <aside className="admin-sidebar">
      <Link className="admin-brand" to="/admin">
        <span className="admin-brand-mark">C9</span>
        <span>C9Studio<small>ADMIN CONSOLE</small></span>
      </Link>
      <nav className="admin-sidebar-nav" aria-label="Điều hướng quản trị">
        {navigation.map(([group, items]) => (
          <div className="admin-nav-group" key={group}>
            <span className="admin-sidebar-label">{group}</span>
            {items.map(([to, label, icon]) => <NavLink key={to} to={to} end onClick={() => setMobileNavOpen(false)} className={({ isActive }) => `admin-sidebar-link${isActive ? " is-active" : ""}`}>
              <span className="admin-sidebar-icon" aria-hidden="true">{icon}</span><span className="admin-sidebar-link-label">{label}{to === "/admin/contacts" && openContactCount > 0 && <b className="admin-contact-nav-count">{openContactCount > 99 ? "99+" : openContactCount}</b>}</span>
            </NavLink>)}
          </div>
        ))}
      </nav>
      <Link className="admin-back-to-site" to="/" onClick={() => setMobileNavOpen(false)}>← Trở về website</Link>
    </aside>
    <div className="admin-workspace">
      <header className="admin-topbar">
        <button type="button" className="admin-mobile-nav-toggle" aria-label={mobileNavOpen ? "Đóng menu quản trị" : "Mở menu quản trị"} aria-expanded={mobileNavOpen} onClick={() => setMobileNavOpen((open) => !open)}><span aria-hidden="true">☰</span></button>
        <div className="admin-breadcrumb">
          <span>Quản trị</span>
          <span aria-hidden="true">/</span>
          {parentCrumb && <><Link className="admin-breadcrumb-link" to={parentCrumb.to}>{parentCrumb.label}</Link><span aria-hidden="true">/</span></>}
          <strong>{title}</strong>
        </div>
        <div className="admin-topbar-account">
          <div className="admin-account-menu" ref={accountMenuRef}>
            <button type="button" className="admin-account-trigger" aria-haspopup="menu" aria-expanded={accountMenuOpen} onClick={() => setAccountMenuOpen((open) => !open)}>
              <span className="admin-account-avatar" aria-hidden="true">{(user?.full_name || user?.email || "A").charAt(0).toUpperCase()}</span>
              <span className="admin-account-name">{user?.full_name || user?.email}<small>Quản trị viên</small></span>
              <span className="admin-account-chevron" aria-hidden="true">⌄</span>
            </button>
            {accountMenuOpen && <div className="admin-account-dropdown" role="menu">
              <div className="admin-account-dropdown-heading"><strong>{user?.full_name || user?.email}</strong><small>{user?.email}</small></div>
              <Link role="menuitem" to="/account" onClick={() => setAccountMenuOpen(false)}>Thông tin tài khoản</Link>
              <Link role="menuitem" to="/account#account-password" onClick={() => setAccountMenuOpen(false)}>Đổi mật khẩu</Link>
              <button role="menuitem" type="button" onClick={handleLogout}>Đăng xuất</button>
            </div>}
          </div>
        </div>
      </header>
      <main className="admin-main">
        <section className={`admin-page ${className}`}>
          <div className={`admin-page-heading${isSubpage ? " is-subpage" : ""}`}>
            <div>
              {backTo && <Link className="admin-subpage-back" to={backTo}>← {backLabel}</Link>}
              <span className="admin-eyebrow">{eyebrow}</span>
              <h1>{title}</h1>
              {subtitle && <p className="admin-subpage-subtitle">{subtitle}</p>}
            </div>
          </div>
          {children}
        </section>
      </main>
    </div>
  </div>;
}

function Sparkline({ values = [] }) {
  const max = Math.max(1, ...values);
  const points = values.map((value, index) => `${values.length < 2 ? 50 : index / (values.length - 1) * 100},${30 - value / max * 26}`).join(" ");
  return <svg className="admin-sparkline" viewBox="0 0 100 32" preserveAspectRatio="none" role="img" aria-label={`Values over time: ${values.join(", ")}`}><title>{values.join(" | ")}</title><polyline points={points} /></svg>;
}

function Stat({ label, value, hint, icon = "◈", trend, series, to }) {
  const Wrapper = to ? Link : "div";
  return <Wrapper className={`admin-stat${to ? " is-link" : ""}`} to={to}>
    <span className="admin-stat-icon" aria-hidden="true">{icon}</span><span>{label}</span><strong>{value}</strong>
    {trend !== undefined && <small className={typeof trend === "string" ? "admin-trend-new" : trend >= 0 ? "admin-trend-up" : "admin-trend-down"}>{typeof trend === "string" ? trend : `${trend >= 0 ? "↗" : "↘"} ${Math.abs(trend)}% so với kỳ trước`}</small>}
    {hint && <small>{hint}</small>}{series && <Sparkline values={series} />}
  </Wrapper>;
}

const percentChange = (current, previous, threshold = 5) => previous === 0 ? "Mới" : previous < threshold ? `${current >= previous ? "+" : "−"}${threshold === 100000 ? vnd(Math.abs(current - previous)) : Math.abs(current - previous)}` : Math.round((current - previous) * 100 / previous);
const aggregatePeriod = (rows, granularity, fields) => {
  const buckets = new Map();
  for (const row of rows) {
    let key = row.day;
    if (granularity === "month") key = row.day.slice(0, 7);
    if (granularity === "week") {
      const date = new Date(`${row.day}T00:00:00Z`);
      date.setUTCDate(date.getUTCDate() - ((date.getUTCDay() + 6) % 7));
      key = date.toISOString().slice(0, 10);
    }
    if (!buckets.has(key)) buckets.set(key, { day: key, ...Object.fromEntries(fields.map((field) => [field, 0])) });
    const bucket = buckets.get(key);
    fields.forEach((field) => { bucket[field] += row[field] || 0; });
  }
  return [...buckets.values()];
};
const ERROR_REASON_LABELS = {
  PROVIDER_UNAVAILABLE: "Dịch vụ AI tạm gián đoạn",
  PROVIDER_ERROR: "Dịch vụ AI gặp lỗi",
  GENERATION_INTERRUPTED: "Tác vụ bị gián đoạn",
  DATABASE_UNAVAILABLE: "Cơ sở dữ liệu tạm gián đoạn",
  RATE_LIMITED: "Vượt giới hạn yêu cầu",
  SYSTEM_ERROR: "Lỗi hệ thống",
  UNKNOWN: "Chưa phân loại",
};

export function AdminDashboard() {
  const [searchParams, setSearchParams] = useSearchParams();
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh" }).format(new Date());
  const from = searchParams.get("from") || (() => { const d = new Date(`${today}T12:00:00`); d.setDate(d.getDate() - 29); return d.toISOString().slice(0, 10); })();
  const to = searchParams.get("to") || today;
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  const [customMode, setCustomMode] = useState(false);
  useEffect(() => {
    if (!searchParams.has("from") || !searchParams.has("to")) setSearchParams({ from, to }, { replace: true });
  }, [from, to, searchParams, setSearchParams]);
  useEffect(() => {
    api(`/api/admin/summary?from=${from}&to=${to}`).then(setSummary).catch((requestError) => setError(requestError.message));
  }, [from, to]);
  const setRange = (start, end) => { setSummary(null); setError(""); setSearchParams({ from: start, to: end }); };
  const chooseRange = (key) => { const end = new Date(`${today}T12:00:00`); if (key === "month") return setRange(`${today.slice(0, 8)}01`, today); if (key === "last_month") { const a = new Date(end.getFullYear(), end.getMonth() - 1, 1, 12); const b = new Date(end.getFullYear(), end.getMonth(), 0, 12); return setRange(a.toISOString().slice(0, 10), b.toISOString().slice(0, 10)); } end.setDate(end.getDate() - Number(key) + 1); setRange(end.toISOString().slice(0, 10), today); };
  const rangeLabel = `${from.slice(8, 10)}/${from.slice(5, 7)} – ${to.slice(8, 10)}/${to.slice(5, 7)}/${to.slice(0, 4)}`;
  const max = Math.max(1, ...(summary?.daily_generations || []).map((day) => day.count));
  const days = summary?.daily_generations || [];
  const types = ["image", "video", "website"];
  const typeTotals = types.map((type) => days.reduce((sum, day) => sum + (day[type] || 0), 0));
  const allTypes = typeTotals.reduce((sum, value) => sum + value, 0);
  const revenueDays = summary?.revenue_daily || [];
  const bucketSize = (summary?.days || 30) <= 31 ? 1 : (summary?.days || 30) <= 120 ? 7 : 30;
  const granularity = bucketSize === 1 ? "day" : bucketSize === 7 ? "week" : "month";
  const chartDays = bucketSize === 1 ? days : aggregatePeriod(days, granularity, ["count", "image", "video", "website"]);
  const chartMax = Math.max(1, ...chartDays.map((day) => day.count));
  const chartRevenue = bucketSize === 1 ? revenueDays : aggregatePeriod(revenueDays, granularity, ["amount"]);


  return <AdminShell eyebrow="ADMINISTRATION" title="Tổng quan hệ thống">
    <section className="admin-period-picker"><strong>{rangeLabel}</strong>{[["7", "7 ngày"], ["30", "30 ngày"], ["90", "90 ngày"], ["month", "Tháng này"], ["last_month", "Tháng trước"]].map(([key, label]) => <button type="button" key={key} onClick={() => { setCustomMode(false); chooseRange(key); }}>{label}</button>)}<button type="button" aria-pressed={customMode} onClick={() => setCustomMode(true)}>Tùy chọn</button>{customMode && <><label>Từ ngày<input type="date" value={from} onChange={(e) => setRange(e.target.value, to)} /></label><label>Đến ngày<input type="date" value={to} onChange={(e) => setRange(from, e.target.value)} /></label></>}</section>
    {error && <p className="login-error" role="alert">{error}</p>}
    {!summary && !error && <p className="library-loading">Đang tải…</p>}
    {summary && <>
      <section className="admin-health-panel" aria-labelledby="admin-health-title">
        <div className="admin-health-heading"><div><h2 id="admin-health-title">Sức khỏe hệ thống</h2><p>{rangeLabel}</p></div><span className="admin-health-window">{rangeLabel}</span></div>
        <div className="admin-health-rates">
          {types.map((type) => {
            const data = summary.generations[type] || { completed: 0, failed: 0, total: 0 };
            const failedRate = data.total ? data.failed / data.total : 0;
            const alert = data.total >= 5 && failedRate > 0.2;
            return <div key={type} className={`admin-health-rate${alert ? " is-alert" : ""}`}>
              <span>{TYPE_LABELS[type]}</span><strong>{data.completed}/{data.total}</strong><small>{data.total ? `${Math.round(data.completed * 100 / data.total)}% thành công` : "Chưa có lượt hoàn tất"}</small>
              {alert && <b className="admin-health-alert">Lỗi trên 20%</b>}
            </div>;
          })}
        </div>
        <div className="admin-error-reasons"><h3>5 lý do lỗi nhiều nhất</h3>
          {(summary.error_reasons || []).length
            ? <ol>{summary.error_reasons.map((reason) => <li key={reason.code}><Link to={`/admin/generations?error_code=${encodeURIComponent(reason.code)}`}><span>{ERROR_REASON_LABELS[reason.code] || "Lỗi đã phân loại"}</span><span className="admin-error-reason-meta"><strong>{reason.count}</strong><span className="admin-error-reason-arrow" aria-hidden="true">→</span></span></Link></li>)}</ol>
            : <p>Chưa ghi nhận lượt lỗi trong kỳ đã chọn.</p>}
        </div>
      </section>
      <div className="admin-stats">
        <Stat icon="♙" label="Người dùng" value={summary.users.total} hint={`+${summary.users.new_in_range} · ${rangeLabel} · ${summary.users.locked} bị khóa`} />
        <Stat icon="₫" label={`Doanh thu · ${rangeLabel}`} value={vnd(summary.revenue)} hint={`${summary.payments} giao dịch thành công`} trend={percentChange(summary.revenue, summary.previous_revenue, 100000)} series={revenueDays.map((day) => day.amount)} />
        <Stat to="/admin/payments?status=pending" icon="◷" label="Thanh toán đang chờ" value={summary.pending_payments} />
        <Stat to="/admin/contacts?handled=false" icon="✉" label="Liên hệ chưa xử lý" value={summary.open_contacts} />
      </div>
      <h2 className="billing-heading">Nội dung tạo · {rangeLabel}</h2>
      <div className="admin-stats">
        {["image", "video", "website"].map((type) => {
          const data = summary.generations[type] || { completed: 0, failed: 0, credits: 0, previous_completed: 0 };
          const field = type === "image" ? "image" : type;
          const series = days.map((day) => day[field] || 0);
          return <Stat key={type} icon={{ image: "▧", video: "▷", website: "⌘" }[type]} label={TYPE_LABELS[type]} value={data.completed}
            hint={`${data.failed} lỗi · ${data.credits} credit đã dùng`} trend={percentChange(data.completed, data.previous_completed)} series={series} />;
        })}
      </div>
      <div className="admin-dashboard-grid">
        <section className="admin-panel">
          <h2 className="billing-heading">Lượt tạo nội dung</h2><p className="admin-panel-caption">Ảnh, video và website được tạo thành công · {rangeLabel}</p>
          <div className="admin-chart admin-chart-stacked" role="img" aria-label={`Lượt tạo nội dung theo loại · ${rangeLabel}`}>
            <div className="admin-chart-axis" aria-hidden="true"><span>{chartMax}</span><span>{Math.round(chartMax / 2)}</span><span>0</span></div>
            {chartDays.map((day) => { const total = day.image + day.video + day.website; return <div key={day.day} className="admin-stack-column" title={`${day.day}: Ảnh ${day.image}, video ${day.video}, website ${day.website}`}>
              <span style={{ height: `${total ? Math.max(4, total / chartMax * 100) : 0}%` }}><i style={{ flex: day.image }} /><i style={{ flex: day.video }} /><i style={{ flex: day.website }} /></span><small>{bucketSize === 1 ? day.day.slice(8) : day.day.slice(5)}</small>
            </div>; })}
          </div>
          <div className="admin-legend"><span>Ảnh</span><span>Video</span><span>Website</span></div>
        </section>
        <section className="admin-panel admin-usage-panel">
          <h2 className="billing-heading">Tỷ lệ sử dụng AI</h2><p className="admin-panel-caption">Tỷ trọng lượt tạo theo từng loại</p>
          <div className="admin-donut" role="img" aria-label={`Usage share: ${allTypes} generations`} title={types.map((type, index) => `${TYPE_LABELS[type]}: ${typeTotals[index]}`).join(" / ")} style={{ "--image-share": `${allTypes ? typeTotals[0] / allTypes * 100 : 0}%`, "--video-share": `${allTypes ? typeTotals[1] / allTypes * 100 : 0}%` }}><strong>{allTypes}</strong><small>lượt tạo</small></div>
          <div className="admin-usage-list">{types.map((type, index) => <span key={type}>{TYPE_LABELS[type]} <b>{allTypes ? Math.round(typeTotals[index] * 100 / allTypes) : 0}%</b></span>)}</div>
        </section>
        <section className="admin-panel">
          <h2 className="billing-heading">Doanh thu</h2><p className="admin-panel-caption">Theo dõi doanh thu theo ngày và tháng</p>
          <div className="admin-revenue-summary"><strong>{vnd(summary.revenue)}</strong><small>{rangeLabel}</small></div>
          {true && <div className="admin-chart admin-revenue-chart" role="img" aria-label={`Doanh thu · ${rangeLabel}`}>
            <div className="admin-chart-axis" aria-hidden="true"><span>{vnd(Math.max(0, ...revenueDays.map((item) => item.amount)))}</span><span>{vnd(Math.max(0, ...revenueDays.map((item) => item.amount)) / 2)}</span><span>0đ</span></div>
            {chartRevenue.map((day) => <div key={day.day} className="admin-bar" title={`${day.day}: ${vnd(day.amount)}`}><span style={{ height: `${Math.max(2, day.amount / Math.max(1, ...chartRevenue.map((item) => item.amount)) * 100)}%` }} /><small>{bucketSize === 1 ? day.day.slice(8) : day.day.slice(5)}</small></div>)}
          </div>}
        </section>
        <section className="admin-panel">
          <h2 className="billing-heading">Hiệu suất AI</h2><p className="admin-panel-caption">Kết quả xử lý · {rangeLabel}</p>
          <div className="admin-performance"><div><strong>{summary.performance.success_rate}%</strong><small>Tỷ lệ thành công</small></div><div><strong>{summary.performance.failed}</strong><small>Thất bại</small></div><div><strong>{summary.performance.avg_processing_seconds}s</strong><small>Thời gian xử lý TB</small></div></div>
          <div className="admin-performance-track" aria-label={`Thành công ${summary.performance.completed}, thất bại ${summary.performance.failed}`}><span style={{ width: `${summary.performance.success_rate}%` }} /></div>
        </section>
      </div>
    </>}
  </AdminShell>;
}

const ADMIN_MODULES = {
  plans: "Gói dịch vụ & thanh toán", images: "Quản lý hình ảnh", videos: "Quản lý video", generations: "Lượt tạo thất bại",
  websites: "Quản lý website", models: "Mô hình AI & API", credits: "Sổ credit",
  settings: "Cài đặt hệ thống", activity: "Nhật ký hoạt động",
};

export function AdminModulePlaceholder() {
  const { module } = useParams();
  const [searchParams] = useSearchParams();
  const title = ADMIN_MODULES[module] || "Trang quản trị";
  const isGenerationsSubpage = module === "generations";
  const errorCode = searchParams.get("error_code");
  const subtitle = isGenerationsSubpage
    ? (errorCode ? `Lý do: ${ERROR_REASON_LABELS[errorCode] || errorCode}` : "Danh sách lượt tạo nội dung thất bại")
    : "";
  return <AdminShell
    eyebrow={isGenerationsSubpage ? "TỔNG QUAN / CHI TIẾT LỖI" : "ADMINISTRATION"}
    title={title}
    subtitle={subtitle}
    isSubpage={isGenerationsSubpage}
    backTo={isGenerationsSubpage ? "/admin" : ""}
    backLabel="Quay lại Tổng quan"
    parentCrumb={isGenerationsSubpage ? { to: "/admin", label: "Tổng quan" } : null}
  >{module === "models" ? <AdminModelsPanel /> : <AdminModuleWorkspace module={module} />}</AdminShell>;
}

function AdminModelsPanel() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [savingModel, setSavingModel] = useState(null);
  const [checkingProvider, setCheckingProvider] = useState(null);
  const [checkedProvider, setCheckedProvider] = useState(null);
  useEffect(() => {
    let active = true;
    api("/api/admin/models")
      .then((result) => { if (active) setData(result); })
      .catch((requestError) => { if (active) setError(requestError.message); });
    return () => { active = false; };
  }, []);

  if (error) return <p className="login-error" role="alert">Không tải được danh sách model: {error}</p>;
  if (!data) return <p className="library-loading">Đang tải model và nhà cung cấp API…</p>;

  const providers = Array.isArray(data.providers) ? data.providers : [];
  const models = Array.isArray(data.models) ? data.models : [];
  async function toggleModel(model) {
    const enabled = !model.enabled;
    if (!window.confirm(`${enabled ? "Bật" : "Tắt"} model “${model.name}”${enabled ? "?" : "? Model sẽ bị ẩn khỏi trang tạo nội dung và server sẽ từ chối yêu cầu mới."}`)) return;
    setSavingModel(model.id); setError("");
    try {
      await api("/api/admin/models/enabled", { method: "PUT", body: JSON.stringify({ generation_type: model.type, model_id: model.id, enabled }) });
      setData((current) => ({ ...current, models: current.models.map((item) => item.id === model.id && item.type === model.type ? { ...item, enabled } : item) }));
    } catch (requestError) { setError(requestError.message); } finally { setSavingModel(null); }
  }
  async function checkProvider(provider) {
    setCheckingProvider(provider.id); setError("");
    try {
      const result = await api(`/api/admin/providers/${provider.id}/check`, { method: "POST" });
      setData((current) => ({ ...current, providers: current.providers.map((item) => item.id === provider.id ? { ...item, ...result } : item) }));
      setCheckedProvider(provider.id);
    } catch (requestError) { setError(requestError.message); } finally { setCheckingProvider(null); }
  }
  const providerStatus = { missing: "Chưa có key", unchecked: "Đã có key, chưa kiểm tra", healthy: "Hoạt động", error: "Đang lỗi" };
  return <div className="admin-models-panel">
    <p className="admin-module-note">{"API key \u0111\u01b0\u1ee3c qu\u1ea3n l\u00fd trong"} <Link to="/admin/settings">{"C\u00e0i \u0111\u1eb7t h\u1ec7 th\u1ed1ng \u2192 API key nh\u00e0 cung c\u1ea5p"}</Link>{". Ki\u1ec3m tra d\u00f9ng endpoint \u0111\u1ecdc t\u00e0i kho\u1ea3n/model, kh\u00f4ng g\u1ecdi t\u1ea1o n\u1ed9i dung."}</p>
    <div className="admin-provider-grid">{providers.map((provider) => <article className="admin-provider-card" key={provider.id}>
      <strong>{provider.name}</strong>
      <span className={`admin-provider-state provider-health-${provider.state}`}>{providerStatus[provider.state] || providerStatus.unchecked}</span>
      {provider.latest_error && <small className="admin-provider-latest-error">Lỗi gần nhất: {provider.latest_error}</small>}
      <small>{provider.checked_at ? `Kiểm tra lúc ${formatDate(provider.checked_at)}` : "Chưa có thời điểm kiểm tra"}</small>
      <button type="button" className="library-action admin-provider-check" disabled={checkingProvider === provider.id} onClick={() => checkProvider(provider)}>{checkingProvider === provider.id ? "Đang kiểm tra…" : checkedProvider === provider.id ? "Kiểm tra lại" : "Kiểm tra"}</button>
    </article>)}</div>
    <h2 className="billing-heading">Danh mục model</h2>
    {models.length ? <div className="data-table-wrap"><table className="data-table admin-model-table"><thead><tr><th>Tên model</th><th>Nhà cung cấp</th><th>Loại</th><th>Mức</th><th>Độ phân giải</th><th>Giá credit</th><th>Tỷ lệ thành công 7 ngày</th><th>Lỗi gần nhất</th><th>Trạng thái</th></tr></thead>
      <tbody>{models.map((model) => <tr key={`${model.type}-${model.id}`}>
        <td><strong>{model.name}</strong><br /><small>{model.id}</small></td><td>{model.provider}</td><td>{TYPE_LABELS[model.type] || model.type}</td><td>{model.level || model.tier || "—"}</td><td>{model.resolution || "—"}</td><td>{model.price}</td><td>{model.total_7d ? `${model.completed_7d}/${model.total_7d}` : "Chưa có lượt"}</td><td>{model.latest_error ? <span className="admin-model-error" title={model.latest_error}>{model.latest_error}{model.latest_error_at && <small>{formatDate(model.latest_error_at)}</small>}</span> : "—"}</td><td><button type="button" className={`admin-model-toggle${model.enabled ? " is-enabled" : ""}`} aria-pressed={model.enabled} disabled={savingModel === model.id || model.locked} onClick={() => toggleModel(model)}>{savingModel === model.id ? "Đang lưu…" : model.enabled ? "Đang bật" : "Đã tắt"}</button></td>
      </tr>)}</tbody>
    </table></div> : <p className="site-hint">Chưa có model nào được cấu hình.</p>}
  </div>;
}

const EMPTY_PLAN = { id: "", name: "", credits: 50, price_vnd: 50000, bonus_percent: 0, featured: false, is_active: true };

function ProviderKeyManager() {
  const [providers, setProviders] = useState(null);
  const [values, setValues] = useState({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [addedBackup, setAddedBackup] = useState({});
  const [checks, setChecks] = useState({});
  const load = useCallback(() => api("/api/admin/provider-keys").then((result) => setProviders(result.items)).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);
  async function save(provider, slot, configured) {
    const id = `${provider}-${slot}`;
    const api_key = (values[id] || "").trim();
    if (!api_key) { setError("Nh\u1eadp API key tr\u01b0\u1edbc khi l\u01b0u."); return; }
    if (configured && !window.confirm(`Thay key ${slot} c\u1ee7a ${provider}? Key hi\u1ec7n t\u1ea1i s\u1ebd b\u1ecb ghi \u0111\u00e8.`)) return;
    setBusy(id); setError("");
    try {
      await api(`/api/admin/provider-keys/${provider}/${slot}`, { method: "PUT", body: JSON.stringify({ api_key }) });
      setValues((current) => ({ ...current, [id]: "" }));
      setChecks((current) => { const next = { ...current }; delete next[id]; return next; });
      await load();
    } catch (e) { setError(e.message); } finally { setBusy(""); }
  }
  async function remove(provider, slot) {
    const id = `${provider}-${slot}`;
    if (!window.confirm(`X\u00f3a ${slot} c\u1ee7a ${provider}? Thao t\u00e1c n\u00e0y s\u1ebd \u0111\u01b0\u1ee3c ghi v\u00e0o Nh\u1eadt k\u00fd ho\u1ea1t \u0111\u1ed9ng.`)) return;
    setBusy(id); setError("");
    try {
      await api(`/api/admin/provider-keys/${provider}/${slot}`, { method: "DELETE" });
      setChecks((current) => { const next = { ...current }; delete next[id]; return next; });
      await load();
    }
    catch (e) { setError(e.message); } finally { setBusy(""); }
  }
  async function check(provider, slot) {
    const id = `${provider}-${slot}`;
    setBusy(`check-${id}`); setError("");
    try {
      const result = await api(`/api/admin/providers/${provider}/check?slot=${slot}`, { method: "POST" });
      setChecks((current) => ({ ...current, [id]: result }));
      await load();
    } catch (e) { setError(e.message); } finally { setBusy(""); }
  }
  const checkLabels = { healthy: "Ho\u1ea1t \u0111\u1ed9ng", invalid_key: "Key kh\u00f4ng h\u1ee3p l\u1ec7", permission_denied: "Thi\u1ebfu quy\u1ec1n", insufficient_credit: "H\u1ebft credit/h\u1ea1n m\u1ee9c", rate_limited: "B\u1ecb gi\u1edbi h\u1ea1n", unavailable: "D\u1ecbch v\u1ee5 kh\u00f4ng ph\u1ea3n h\u1ed3i", rejected: "B\u1ecb t\u1eeb ch\u1ed1i", missing: "Ch\u01b0a c\u00f3 key" };
  return <section className="admin-provider-keys">
    <div className="admin-provider-keys-heading"><div><h2>{"API key nh\u00e0 cung c\u1ea5p"}</h2><p>{"Key \u0111\u01b0\u1ee3c m\u00e3 h\u00f3a tr\u00ean m\u00e1y ch\u1ee7; gi\u00e1 tr\u1ecb key kh\u00f4ng \u0111\u01b0\u1ee3c tr\u1ea3 v\u1ec1 tr\u00ecnh duy\u1ec7t."}</p></div></div>
    {error && <p className="login-error" role="alert">{error}</p>}
    {!providers ? <p className="library-loading">{"\u0110ang t\u1ea3i danh s\u00e1ch key\u2026"}</p> : providers.map((provider) => {
      const visibleBackups = provider.keys.filter((key) => key.slot === "primary" || key.configured || addedBackup[provider.provider] === key.slot);
      const nextBackup = provider.keys.find((key) => key.slot !== "primary" && !key.configured && addedBackup[provider.provider] !== key.slot);
      return <details className="admin-key-provider" key={provider.provider}>
        <summary className="admin-key-provider-title"><strong>{provider.name}</strong><span>{provider.keys.some((key) => key.configured) ? "C\u00f3 key \u0111\u00e3 c\u1ea5u h\u00ecnh" : "Ch\u01b0a c\u1ea5u h\u00ecnh key"}</span></summary>
        <div className="admin-key-slots">{visibleBackups.map((key) => {
          const id = `${provider.provider}-${key.slot}`;
          const checkResult = checks[id] || { state: key.check_state, message: key.check_message, checked_at: key.checked_at };
          return <div className="admin-key-slot" key={key.slot}>
            <div className="admin-key-slot-info"><strong>{key.label}</strong><span className={key.configured ? "is-configured" : ""}>{key.configured ? `${key.masked} \u00b7 ${key.source === "environment" ? "M\u00e1y ch\u1ee7" : "\u0110\u00e3 l\u01b0u"}` : "Ch\u01b0a c\u00f3 key"}</span>
              {checkResult.state && <small className={`admin-key-check-state is-${checkResult.state}`}>{checkLabels[checkResult.state] || checkResult.state}{checkResult.message ? ` \u00b7 ${checkResult.message}` : ""}</small>}
              {checkResult.checked_at && <small>{`Ki\u1ec3m tra l\u00fac ${formatDate(checkResult.checked_at)}`}</small>}
            </div>
            <input aria-label={`${provider.name} ${key.label}`} type="password" autoComplete="new-password" value={values[id] || ""} onChange={(event) => setValues((current) => ({ ...current, [id]: event.target.value }))} placeholder={key.configured ? "Nh\u1eadp key m\u1edbi \u0111\u1ec3 thay" : "D\u00e1n API key"} />
            <div className="admin-key-actions">
              <button type="button" className="library-action" disabled={Boolean(busy)} onClick={() => save(provider.provider, key.slot, key.configured)}>{busy === id ? "\u0110ang l\u01b0u\u2026" : key.configured ? "Thay key" : "L\u01b0u key"}</button>
              {key.configured && <button type="button" className="library-action admin-key-check" disabled={Boolean(busy)} onClick={() => check(provider.provider, key.slot)}>{busy === `check-${id}` ? "\u0110ang ki\u1ec3m tra\u2026" : "Ki\u1ec3m tra"}</button>}
              {key.source === "database" && <button type="button" className="library-action admin-key-remove" disabled={Boolean(busy)} onClick={() => remove(provider.provider, key.slot)}>{"X\u00f3a"}</button>}
            </div>
          </div>;
        })}</div>
        {nextBackup && <button type="button" className="admin-add-provider-key" onClick={() => setAddedBackup((current) => ({ ...current, [provider.provider]: nextBackup.slot }))}>{"+ Th\u00eam key d\u1ef1 ph\u00f2ng"}</button>}
      </details>;
    })}
    <p className="admin-module-note">{"M\u1edbi ch\u1ec9 ki\u1ec3m tra key qua endpoint \u0111\u1ecdc danh s\u00e1ch/t\u00e0i kho\u1ea3n, kh\u00f4ng t\u1ea1o n\u1ed9i dung. Fallback hi\u1ec7n t\u1ea1i ch\u1ec9 ti\u1ebfp t\u1ee5c key sau khi nh\u00e0 cung c\u1ea5p tr\u1ea3 401/403; timeout, 402, 429 v\u00e0 l\u1ed7i 5xx kh\u00f4ng chuy\u1ec3n key."}</p>
  </section>;
}

function AdminModuleWorkspace({ module }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState(EMPTY_PLAN);
  const [editing, setEditing] = useState(null);
  const [editingSnapshot, setEditingSnapshot] = useState(null);
  const [planModalOpen, setPlanModalOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [selectedPrompt, setSelectedPrompt] = useState(null);
  const [page, setPage] = useState(0);
  const pageSize = 20;
  const endpoint = ({ plans: "/billing-packages", images: "/generations?type=image", videos: "/generations?type=video", websites: "/generations?type=website", generations: "/generations", credits: "/credits", activity: "/activity" })[module];
  const pageable = ["images", "videos", "websites", "credits", "activity"].includes(module);
  const load = useCallback(() => {
    if (!endpoint) return undefined;
    const [path, query = ""] = endpoint.split("?");
    const params = new URLSearchParams(query);
    if (["images", "videos", "websites", "generations"].includes(module)) {
      const reason = searchParams.get("error_code");
      if (reason) params.set("error_code", reason);
      for (const key of ["status", "model", "email", "start_date", "end_date", "generation_id"]) {
        const value = searchParams.get(key);
        if (value) params.set(key, value);
      }
      params.set("limit", String(pageSize));
      params.set("offset", String(page * pageSize));
    } else if (module === "credits") {
      for (const key of ["email", "type", "start_date", "end_date"]) {
        const value = searchParams.get(key);
        if (value) params.set(key, value);
      }
      params.set("limit", String(pageSize));
      params.set("offset", String(page * pageSize));
    } else if (module === "activity") {
      for (const key of ["admin_email", "entity", "start_date", "end_date"]) {
        const value = searchParams.get(key);
        if (value) params.set(key, value);
      }
      params.set("limit", String(pageSize));
      params.set("offset", String(page * pageSize));
    } else if (pageable) {
      params.set("limit", String(pageSize));
      params.set("offset", String(page * pageSize));
    }
    return api(`/api/admin${path}?${params}`).then(setData).catch((e) => setError(e.message));
  }, [endpoint, pageable, page, module, searchParams]);
  useEffect(() => { setData(null); setError(""); load(); }, [load]);

  async function savePlan(event) {
    event.preventDefault();
    const nextCredits = Number(form.credits);
    const nextPrice = Number(form.price_vnd);
    const changed = editingSnapshot && (nextCredits !== editingSnapshot.credits || nextPrice !== editingSnapshot.price_vnd);
    if (changed && !window.confirm(`X\u00e1c nh\u1eadn thay \u0111\u1ed5i g\u00f3i:\nGi\u00e1: ${vnd(editingSnapshot.price_vnd)} \u2192 ${vnd(nextPrice)}\nCredit: ${editingSnapshot.credits} \u2192 ${nextCredits}`)) return;
    setSaving(true); setError("");
    try {
      const payload = { ...form, credits: Number(form.credits), price_vnd: Number(form.price_vnd), bonus_percent: Number(form.bonus_percent) };
      await api(`/api/admin/billing-packages/${payload.id}`, { method: "PUT", body: JSON.stringify(payload) });
      setForm(EMPTY_PLAN); setEditing(null); setEditingSnapshot(null); setPlanModalOpen(false); await load();
    } catch (e) { setError(e.message); } finally { setSaving(false); }
  }
  function editPlan(plan) { setEditing(plan.id); setEditingSnapshot({ credits: plan.credits, price_vnd: plan.price_vnd }); setForm(plan); setPlanModalOpen(true); }
  function addPlan() { setEditing(null); setEditingSnapshot(null); setForm(EMPTY_PLAN); setPlanModalOpen(true); }
  const generationModule = ["images", "videos", "websites", "generations"].includes(module);
  function updateGenerationFilter(key, value) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value); else next.delete(key);
    next.delete("offset");
    setPage(0);
    setSearchParams(next);
  }
  function updateCreditFilter(key, value) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value); else next.delete(key);
    next.delete("offset");
    setPage(0);
    setSearchParams(next);
  }
  function updateActivityFilter(key, value) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value); else next.delete(key);
    next.delete("offset");
    setPage(0);
    setSearchParams(next);
  }
  return <>
    {error && <p className="login-error" role="alert">{error}</p>}
    {module === "videos" && data?.provider_stats && <section className="admin-video-provider-stats" aria-label="Thống kê video 7 ngày">
      <h2>7 ngày qua theo nhà cung cấp</h2>
      <div>{data.provider_stats.map((stat) => <article key={stat.provider}>
        <strong>{stat.provider === "kie" ? "Kie AI" : stat.provider === "agnes" ? "Agnes" : stat.provider}</strong>
        <span>Thành công / tổng: <b>{stat.completed} / {stat.total}</b></span>
        <small>{stat.last_error_at ? `Lỗi gần nhất: ${stat.last_error || stat.last_error_code || "Không rõ"} · ${formatDate(stat.last_error_at)}` : "Chưa có lỗi trong 7 ngày"}</small>
      </article>)}</div>
    </section>}
    {module === "plans" && <>
      <p className="admin-module-note">Các gói ở đây được hiển thị trực tiếp trên trang bảng giá và dùng khi khách hàng thanh toán. Mã gói không đổi để giữ lịch sử giao dịch.</p>
      {planModalOpen && <div className="admin-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !saving) setPlanModalOpen(false); }}>
      <section className="admin-modal admin-plan-modal" role="dialog" aria-modal="true" aria-labelledby="admin-plan-modal-title">
      <button type="button" className="admin-modal-close" aria-label="Đóng" disabled={saving} onClick={() => setPlanModalOpen(false)}>{"\u00d7"}</button>
      <form className="admin-module-form admin-plan-form" onSubmit={savePlan}>
        <h2 id="admin-plan-modal-title">{editing ? `Cập nhật gói ${editing}` : "Thêm gói dịch vụ"}</h2>
        <div className="admin-form-grid">
          <label>Mã gói<input required maxLength={50} pattern="[a-z0-9_-]+" value={form.id} disabled={Boolean(editing)} onChange={(e) => setForm({ ...form, id: e.target.value })} placeholder="pro" /></label>
          <label>Tên hiển thị<input required maxLength={100} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label>Credit<input type="number" min="1" required value={form.credits} onChange={(e) => setForm({ ...form, credits: e.target.value })} /></label>
          <label>Giá (VNĐ)<input type="number" min="1" required value={form.price_vnd} onChange={(e) => setForm({ ...form, price_vnd: e.target.value })} /></label>
          <label>Credit tặng thêm (%)<input type="number" min="0" max="500" required value={form.bonus_percent} onChange={(e) => setForm({ ...form, bonus_percent: e.target.value })} /></label>
          <label className="admin-form-checkbox"><input type="checkbox" checked={form.featured} onChange={(e) => setForm({ ...form, featured: e.target.checked })} /> Gắn nhãn phổ biến</label>
          <label className="admin-form-checkbox"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Đang mở bán</label>
        </div>
        {editingSnapshot && (Number(form.credits) !== editingSnapshot.credits || Number(form.price_vnd) !== editingSnapshot.price_vnd) && <div className="admin-plan-change-summary" role="status"><strong>X\u00e1c nh\u1eadn thay \u0111\u1ed5i</strong><span>Gi\u00e1: {vnd(editingSnapshot.price_vnd)} \u2192 {vnd(Number(form.price_vnd))}</span><span>Credit: {editingSnapshot.credits} \u2192 {Number(form.credits)}</span></div>}
        <div className="admin-modal-actions"><button type="button" className="library-filter" disabled={saving} onClick={() => setPlanModalOpen(false)}>Hủy</button><button className="btn primary" disabled={saving}>{saving ? "Đang lưu…" : "Lưu gói"}</button></div>
      </form>
      </section></div>}
      {data && <>
        <div className="admin-plan-section-heading"><h2 className="billing-heading">Gói đang quản lý</h2><button type="button" className="btn primary" onClick={addPlan}>+ Thêm gói</button></div>
        <div className="admin-plan-table-wrap data-table-wrap"><table className="data-table admin-plan-table"><thead><tr><th>Gói</th><th className="is-number">Credit</th><th className="is-number">Giá</th><th className="is-number">Ưu đãi</th><th className="is-number">Thanh toán thành công</th><th>Trạng thái</th><th></th></tr></thead><tbody>{data.items.map((p) => <tr key={p.id}><td><strong>{p.name}</strong><br /><small>{p.id}</small></td><td className="is-number">{p.credits}</td><td className="is-number">{vnd(p.price_vnd)}</td><td className="is-number">{p.bonus_percent}%{p.featured ? " · Phổ biến" : ""}</td><td className="is-number">{p.payments_count}</td><td><span className={`library-status status-${p.is_active ? "completed" : "failed"}`}>{p.is_active ? "Đang mở bán" : "Đã ẩn"}</span></td><td><button type="button" className="library-action admin-plan-edit-button" aria-label={`Sửa gói ${p.name}`} onClick={() => editPlan(p)}>Sửa</button></td></tr>)}</tbody></table></div>
      </>}
    </>}
    {generationModule && <div className="admin-generation-filters">
      <label>Trạng thái<select value={searchParams.get("status") || ""} onChange={(event) => updateGenerationFilter("status", event.target.value)}>
        <option value="">Tất cả</option><option value="completed">Hoàn tất</option><option value="processing">Đang xử lý</option><option value="failed">Thất bại</option><option value="unrefunded">Lỗi chưa hoàn</option>
      </select></label>
      <label>Mô hình<select value={searchParams.get("model") || ""} onChange={(event) => updateGenerationFilter("model", event.target.value)}><option value="">Tất cả mô hình</option>{(data?.models || []).map((modelName) => <option key={modelName} value={modelName}>{modelName}</option>)}</select></label>
      <label>Email<input type="search" value={searchParams.get("email") || ""} onChange={(event) => updateGenerationFilter("email", event.target.value)} placeholder="email người dùng" /></label>
      <label>Từ ngày<input type="date" value={searchParams.get("start_date") || ""} onChange={(event) => updateGenerationFilter("start_date", event.target.value)} /></label>
      <label>Đến ngày<input type="date" value={searchParams.get("end_date") || ""} onChange={(event) => updateGenerationFilter("end_date", event.target.value)} /></label>
      <button type="button" className="library-filter admin-clear-generation-filters" disabled={!searchParams.has("status") && !searchParams.has("model") && !searchParams.has("email") && !searchParams.has("start_date") && !searchParams.has("end_date")} onClick={() => { const next = new URLSearchParams(searchParams); ["status", "model", "email", "start_date", "end_date", "offset"].forEach((key) => next.delete(key)); setPage(0); setSearchParams(next); }}>Xóa lọc</button>
    </div>}
    {generationModule && data && <><div className="data-table-wrap"><table className="data-table admin-generation-table"><thead><tr><th>Kết quả</th><th>Thời gian / Người dùng</th><th>Mô hình / Prompt</th><th>Credit</th><th>Trạng thái</th></tr></thead><tbody>{data.items.map((item) => {
      const tone = item.status === "completed" ? "completed" : item.status === "failed" ? "failed" : "processing";
      const refundLabel = item.refunded_credits >= item.credits && item.refunded_credits > 0 ? `Đã hoàn ${item.refunded_credits}` : item.refunded_credits > 0 ? `Hoàn một phần ${item.refunded_credits}` : item.status === "failed" ? "Chưa hoàn" : "";
      return <tr key={item.id} className="admin-generation-row" tabIndex={0} aria-haspopup="dialog" aria-label={`Xem chi tiết yêu cầu: ${item.prompt || "Không rõ"}`} onClick={() => setSelectedPrompt(item)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setSelectedPrompt(item); } }}>
        <td>{item.thumbnail_url ? <img className="admin-generation-thumbnail" src={item.thumbnail_url} alt={`Ảnh kết quả ${item.model || ""}`} loading="lazy" /> : <span className="admin-generation-no-thumbnail">—</span>}</td>
        <td><strong className="admin-generation-user-date">{formatDate(item.created_at)}</strong><span className="admin-generation-user-email">{item.email}</span></td>
        <td><strong className="admin-generation-model" title={item.model || "Không rõ"}>{item.model || "Không rõ"}</strong><span className="admin-generation-prompt" title={item.prompt || "Không có prompt"}>{item.prompt || ""}</span>{item.error && <span className="admin-generation-error-hint">Có lỗi · mở chi tiết</span>}</td>
        <td>{item.credits}{refundLabel && <small className="admin-refund-status">{refundLabel}</small>}</td>
        <td><span className={`library-status status-${tone}`}>{GENERATION_STATUS_LABELS[item.status] || "Đang xử lý"}</span>{item.website?.status === "suspended" && <small className="admin-website-suspended-label">Đã gỡ xuất bản</small>}</td>
      </tr>;
    })}</tbody></table>{data.items.length === 0 && <p className="library-loading">Không có lượt tạo nào phù hợp bộ lọc.</p>}</div><AdminPager page={page} total={data.total} pageSize={pageSize} onPage={setPage} /></>}
    {module === "credits" && data && <>
      <p className="admin-module-note">Sổ chỉ đọc; giao dịch gốc không thể sửa hoặc xóa.</p>
      <div className="admin-credit-filters">
        <label>Email<input type="search" value={searchParams.get("email") || ""} onChange={(event) => updateCreditFilter("email", event.target.value)} placeholder="Tìm email" /></label>
        <label>Loại<select value={searchParams.get("type") || ""} onChange={(event) => updateCreditFilter("type", event.target.value)}><option value="">Tất cả loại</option>{data.types.map((type) => <option key={type.value} value={type.value}>{type.label}</option>)}</select></label>
        <label>Từ ngày<input type="date" value={searchParams.get("start_date") || ""} onChange={(event) => updateCreditFilter("start_date", event.target.value)} /></label>
        <label>Đến ngày<input type="date" value={searchParams.get("end_date") || ""} onChange={(event) => updateCreditFilter("end_date", event.target.value)} /></label>
        <button type="button" className="library-filter" disabled={!searchParams.has("email") && !searchParams.has("type") && !searchParams.has("start_date") && !searchParams.has("end_date")} onClick={() => { const next = new URLSearchParams(searchParams); ["email", "type", "start_date", "end_date", "offset"].forEach((key) => next.delete(key)); setPage(0); setSearchParams(next); }}>Xóa lọc</button>
      </div>
      <div className="admin-credit-totals"><article><small>Tổng cộng vào</small><strong>+{data.total_added}</strong></article><article><small>Tổng trừ đi</small><strong>−{data.total_deducted}</strong></article><article><small>Ròng theo bộ lọc</small><strong>{data.net > 0 ? "+" : ""}{data.net}</strong></article><span>{data.total} giao dịch</span></div>
      <div className="data-table-wrap"><table className="data-table admin-credit-table"><thead><tr><th>Thời gian</th><th>Người dùng</th><th>Loại</th><th className="is-number">Biến động</th><th className="is-number">Số dư sau</th><th>Ghi chú</th><th>Liên kết</th></tr></thead><tbody>{data.items.map((c) => <tr key={c.id}>
        <td>{formatDate(c.created_at)}</td><td>{c.email}</td><td>{c.type_label}</td>
        <td className={`is-number ${c.amount < 0 ? "is-negative" : "is-positive"}`}>{c.amount > 0 ? "+" : ""}{c.amount}</td>
        <td className="is-number">{c.balance_after}</td><td>{c.description === "Refund for a failed generation" ? "Hoàn credit do tạo nội dung thất bại" : c.description}</td>
        <td>{c.generation_id && <Link to={`/admin/${c.type === "spend_video" ? "videos" : c.type === "spend_website" ? "websites" : "images"}?generation_id=${c.generation_id}`}>Lượt tạo</Link>}{c.generation_id && c.payment_id && " · "}{c.payment_id && <Link to={`/admin/payments?q=${c.payment_id}`}>Thanh toán</Link>}{!c.generation_id && !c.payment_id && "—"}</td>
      </tr>)}</tbody></table>{data.items.length === 0 && <p className="library-loading">Không có giao dịch phù hợp bộ lọc.</p>}</div>
      <AdminPager page={page} total={data.total} pageSize={pageSize} onPage={setPage} />
    </>}
    {module === "settings" && <ProviderKeyManager />}
    {module === "activity" && <div className="admin-generation-filters admin-activity-filters">
      <label>Quản trị viên<input type="search" value={searchParams.get("admin_email") || ""} onChange={(e) => updateActivityFilter("admin_email", e.target.value)} placeholder="Tìm email" /></label>
      <label>Đối tượng<select value={searchParams.get("entity") || ""} onChange={(e) => updateActivityFilter("entity", e.target.value)}><option value="">Tất cả</option><option value="user">Tài khoản</option><option value="billing_package">Gói credit</option><option value="plan">Gói dịch vụ</option><option value="ai_model">Model</option><option value="provider_api_key">API key</option><option value="website">Website</option><option value="contact">Liên hệ</option><option value="setting">Cài đặt</option></select></label>
      <label>Từ ngày<input type="date" value={searchParams.get("start_date") || ""} onChange={(e) => updateActivityFilter("start_date", e.target.value)} /></label>
      <label>Đến ngày<input type="date" value={searchParams.get("end_date") || ""} onChange={(e) => updateActivityFilter("end_date", e.target.value)} /></label>
      <button type="button" className="library-filter" disabled={!['admin_email', 'entity', 'start_date', 'end_date'].some((key) => searchParams.has(key))} onClick={() => { const next = new URLSearchParams(searchParams); ["admin_email", "entity", "start_date", "end_date", "offset"].forEach((key) => next.delete(key)); setPage(0); setSearchParams(next); }}>Xóa lọc</button>
    </div>}
    {module === "activity" && data && <><div className="data-table-wrap"><table className="data-table admin-activity-table"><thead><tr><th>Thời gian</th><th>Quản trị viên</th><th>Hoạt động</th><th>Đối tượng</th><th>Chi tiết</th></tr></thead><tbody>{data.items.map((a) => <tr key={a.id} className={a.highlight ? "admin-activity-highlight" : ""}><td>{formatDate(a.created_at)}</td><td>{a.admin}</td><td>{a.summary}</td><td>{a.entity}</td><td><details><summary>Mở</summary><pre>{JSON.stringify(a.details, null, 2)}</pre></details></td></tr>)}</tbody></table>{data.items.length === 0 && <p className="library-loading">Không có hoạt động phù hợp bộ lọc.</p>}</div><AdminPager page={page} total={data.total} pageSize={pageSize} onPage={setPage} /></>}
    {selectedPrompt && <GenerationPromptModal item={selectedPrompt} onClose={() => setSelectedPrompt(null)} onUnpublished={() => { setSelectedPrompt(null); load(); }} />}
    {module !== "settings" && !data && !error && <p className="library-loading">Đang tải…</p>}
  </>;
}

function CreditAdjuster({ target, onDone, onError }) {
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const closeOnEscape = (event) => { if (event.key === "Escape" && !saving) onDone(false); };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onDone, saving]);
  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await api(`/api/admin/users/${target.id}/credits`, {
        method: "POST",
        body: JSON.stringify({ amount: Number(amount), reason }),
      });
      onDone();
    } catch (requestError) {
      setError(requestError.message);
      onError(requestError.message);
      setSaving(false);
    }
  }
  return <div className="admin-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !saving) onDone(false); }}>
    <section className="admin-modal" role="dialog" aria-modal="true" aria-labelledby="credit-modal-title">
      <button type="button" className="admin-modal-close" aria-label="Đóng" disabled={saving} onClick={() => onDone(false)}>×</button>
      <span className="admin-modal-eyebrow">QUẢN LÝ SỐ DƯ</span>
      <h2 id="credit-modal-title">Điều chỉnh credit</h2>
      <p className="admin-modal-user">{target.full_name || target.email}<small>{target.email}</small></p>
      <p className="admin-modal-balance">Số dư hiện tại <strong>{target.credits_balance} credit</strong></p>
      <form className="admin-modal-form" onSubmit={submit}>
        <label>Số credit cần điều chỉnh<input autoFocus type="number" required placeholder="Ví dụ: 50 hoặc -20" value={amount} onChange={(event) => setAmount(event.target.value)} /></label>
        <small className="admin-modal-hint">Nhập số dương để cộng, số âm để trừ credit.</small>
        <label>Lý do<input required maxLength={300} placeholder="Lý do (được ghi vào sổ cái)" value={reason} onChange={(event) => setReason(event.target.value)} /></label>
        {error && <p className="login-error" role="alert">{error}</p>}
        <div className="admin-modal-actions">
          <button type="button" className="library-filter" disabled={saving} onClick={() => onDone(false)}>Hủy</button>
          <button type="submit" className="btn primary" disabled={saving || !amount || Number(amount) === 0}>{saving ? "Đang lưu…" : "Xác nhận điều chỉnh"}</button>
        </div>
      </form>
    </section>
  </div>;
}

const USER_ACTION_CONFIG = {
  promote: {
    title: "Cấp quyền admin",
    description: "Người dùng này sẽ có toàn quyền quản trị. Vui lòng nhập lại mật khẩu của chính bạn.",
    confirmLabel: "Cấp quyền admin",
    passwordRequired: true,
  },
  demote: {
    title: "Thu hồi quyền admin",
    description: "Người dùng này sẽ chỉ còn quyền của tài khoản thường.",
    confirmLabel: "Thu hồi quyền",
  },
  ban: {
    title: "Khóa tài khoản",
    description: "Người dùng sẽ bị đăng xuất ngay và không thể đăng nhập.",
    confirmLabel: "Khóa tài khoản",
    reasonRequired: true,
  },
  unban: {
    title: "Mở khóa tài khoản",
    description: "Người dùng có thể đăng nhập lại sau khi tài khoản được mở khóa.",
    confirmLabel: "Mở khóa",
  },
};

function UserActionConfirmModal({ target, kind, onConfirm, onClose }) {
  const config = USER_ACTION_CONFIG[kind];
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const closeOnEscape = (event) => {
      if (event.key === "Escape" && !saving) onClose();
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose, saving]);

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    const patch = kind === "promote"
      ? { role: "admin", current_password: password }
      : kind === "demote"
        ? { role: "user" }
        : kind === "ban"
          ? { is_active: false, reason }
          : { is_active: true };
    const success = await onConfirm(patch);
    if (success) onClose();
    else setSaving(false);
  }

  return <div className="admin-modal-backdrop" onMouseDown={(event) => {
    if (event.target === event.currentTarget && !saving) onClose();
  }}>
    <section className="admin-modal admin-confirm-modal" role="dialog" aria-modal="true" aria-labelledby="user-action-title">
      <button type="button" className="admin-modal-close" aria-label="Đóng" disabled={saving} onClick={onClose}>×</button>
      <span className="admin-modal-eyebrow">XÁC NHẬN THAO TÁC</span>
      <h2 id="user-action-title">{config.title}</h2>
      <p className="admin-modal-user">{target.full_name || "(chưa đặt tên)"}<small>{target.email}</small></p>
      <p className="admin-modal-hint">{config.description}</p>
      <form className="admin-modal-form" onSubmit={submit}>
        {config.passwordRequired && <label>Mật khẩu quản trị
          <input autoFocus type="password" autoComplete="current-password" required maxLength={128}
            value={password} onChange={(event) => setPassword(event.target.value)} />
        </label>}
        {config.reasonRequired && <label>Lý do khóa
          <input autoFocus required maxLength={300} placeholder="Ví dụ: vi phạm chính sách"
            value={reason} onChange={(event) => setReason(event.target.value)} />
        </label>}
        <div className="admin-modal-actions">
          <button type="button" className="library-filter" disabled={saving} onClick={onClose}>Hủy</button>
          <button type="submit" className={`btn ${kind === "ban" ? "danger" : "primary"}`} disabled={saving ||
            (config.passwordRequired && !password) || (config.reasonRequired && !reason.trim())}>
            {saving ? "Đang xử lý…" : config.confirmLabel}
          </button>
        </div>
      </form>
    </section>
  </div>;
}

function PasswordResetConfirmModal({ target, onConfirm, onClose }) {
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const closeOnEscape = (event) => {
      if (event.key === "Escape" && !saving) onClose();
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose, saving]);

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    const success = await onConfirm();
    if (success) onClose();
    else setSaving(false);
  }

  return <div className="admin-modal-backdrop" onMouseDown={(event) => {
    if (event.target === event.currentTarget && !saving) onClose();
  }}>
    <section className="admin-modal admin-confirm-modal" role="dialog" aria-modal="true"
      aria-labelledby="password-reset-title">
      <button type="button" className="admin-modal-close" aria-label="Đóng" disabled={saving} onClick={onClose}>×</button>
      <span className="admin-modal-eyebrow">GỬI EMAIL ĐẶT LẠI MẬT KHẨU</span>
      <h2 id="password-reset-title">Gửi liên kết đặt lại mật khẩu</h2>
      <p className="admin-modal-user">{target.full_name || "(chưa đặt tên)"}<small>{target.email}</small></p>
      <p className="admin-modal-hint">Admin chỉ gửi email. Không xem hoặc tự đặt mật khẩu của người dùng.</p>
      <form className="admin-modal-form" onSubmit={submit}>
        <div className="admin-modal-actions">
          <button type="button" className="library-filter" disabled={saving} onClick={onClose}>Hủy</button>
          <button type="submit" className="btn primary" disabled={saving}>
            {saving ? "Đang gửi…" : "Gửi email"}
          </button>
        </div>
      </form>
    </section>
  </div>;
}

function UserActionMenu({ item, self, onRole, onReset, onStatus }) {
  const [open, setOpen] = useState(false);
  const menuRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const closeMenu = (event) => {
      if (event.type === "keydown" && event.key === "Escape") setOpen(false);
      if (event.type === "pointerdown" && !menuRef.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", closeMenu);
    document.addEventListener("keydown", closeMenu);
    return () => {
      document.removeEventListener("pointerdown", closeMenu);
      document.removeEventListener("keydown", closeMenu);
    };
  }, [open]);

  return <div className="admin-action-menu" ref={menuRef}>
    <button type="button" className="library-action admin-action-menu-trigger"
      aria-haspopup="menu" aria-expanded={open} aria-label={`Thao tác với ${item.email}`}
      onClick={() => setOpen((current) => !current)}>⋯</button>
    {open && <div className="admin-action-menu-popup" role="menu">
      <button type="button" role="menuitem" disabled={self}
        onClick={() => { setOpen(false); onRole(item); }}>
        {item.role === "admin" ? "Thu hồi quyền admin" : "Cấp quyền admin"}
      </button>
      <button type="button" role="menuitem" onClick={() => { setOpen(false); onReset(item); }}>
        Gửi email đặt lại mật khẩu
      </button>
      <button type="button" role="menuitem" disabled={self}
        className="is-danger" onClick={() => { setOpen(false); onStatus(item); }}>
        {item.is_active ? "Khóa tài khoản" : "Mở khóa tài khoản"}
      </button>
    </div>}
  </div>;
}

export function AdminUsers() {
  const { user: me } = useAuth();
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [neverLogin, setNeverLogin] = useState(false);
  const [sort, setSort] = useState("created_at");
  const [page, setPage] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [adjusting, setAdjusting] = useState(null);
  const [confirming, setConfirming] = useState(null);
  const [resetTarget, setResetTarget] = useState(null);
  const [toast, setToast] = useState(null);
  const pageSize = 20;

  const showToast = useCallback((message, tone = "success") => {
    setToast({ message, tone });
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = window.setTimeout(() => setToast(null), 3500);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setPage(0);
      setSearch(query.trim());
    }, 350);
    return () => window.clearTimeout(timer);
  }, [query]);

  const load = useCallback(() => {
    const params = new URLSearchParams({ q: search, limit: String(pageSize), offset: String(page * pageSize) });
    if (role) params.set("role", role);
    if (status) params.set("status", status);
    if (neverLogin) params.set("never_login", "true");
    params.set("sort", sort);
    return api(`/api/admin/users?${params}`).then(setData).catch((requestError) => setError(requestError.message));
  }, [search, page, role, status, neverLogin, sort]);
  useEffect(() => {
    load();
  }, [load]);

  async function update(target, patch, successMessage) {
    setError("");
    try {
      await api(`/api/admin/users/${target.id}`, { method: "PATCH", body: JSON.stringify(patch) });
      await load();
      showToast(successMessage);
      return true;
    } catch (requestError) {
      setError(requestError.message);
      showToast(requestError.message, "error");
      return false;
    }
  }

  async function sendPasswordReset(target) {
    try {
      await api(`/api/admin/users/${target.id}/password-reset`, { method: "POST" });
      showToast("Đã gửi email đặt lại mật khẩu.");
      return true;
    } catch (requestError) {
      showToast(requestError.message, "error");
      return false;
    }
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / pageSize)) : 1;
  return <AdminShell eyebrow="ADMINISTRATION / USERS" title="Quản lý người dùng">
    <div className="admin-user-toolbar">
      <form className="admin-search" onSubmit={(event) => { event.preventDefault(); setPage(0); setSearch(query.trim()); }}>
        <input type="search" placeholder="Tìm theo email hoặc họ tên" value={query}
          onChange={(event) => setQuery(event.target.value)} />
        <button type="submit" className="library-filter">Tìm</button>
      </form>
      <div className="admin-user-filters">
        <label>Vai trò
          <select value={role} onChange={(event) => { setPage(0); setRole(event.target.value); }}>
            <option value="">Tất cả vai trò</option>
            <option value="user">USER</option>
            <option value="admin">ADMIN</option>
          </select>
        </label>
        <label>Trạng thái
          <select value={status} onChange={(event) => { setPage(0); setStatus(event.target.value); }}>
            <option value="">Tất cả trạng thái</option>
            <option value="ACTIVE">Hoạt động</option>
            <option value="BANNED">Bị khóa</option>
          </select>
        </label>
        <label>Sắp xếp
          <select value={sort} onChange={(event) => { setPage(0); setSort(event.target.value); }}>
            <option value="created_at">Ngày đăng ký mới nhất</option>
            <option value="credits">Credit cao nhất</option>
            <option value="last_login">Đăng nhập gần nhất</option>
          </select>
        </label>
        <label className="admin-user-never">
          <input type="checkbox" checked={neverLogin}
            onChange={(event) => { setPage(0); setNeverLogin(event.target.checked); }} />
          Chưa từng đăng nhập
        </label>
      </div>
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
    {adjusting && <CreditAdjuster target={adjusting}
      onDone={(changed = true) => {
        setAdjusting(null);
        if (changed) {
          load();
          showToast("Đã điều chỉnh credit.");
        }
      }}
      onError={(message) => showToast(message, "error")} />}
    {confirming && <UserActionConfirmModal target={confirming.target} kind={confirming.kind}
      onClose={() => setConfirming(null)}
      onConfirm={(patch) => {
        const messages = {
          promote: "Đã cấp quyền admin.",
          demote: "Đã thu hồi quyền admin.",
          ban: "Đã khóa tài khoản.",
          unban: "Đã mở khóa tài khoản.",
        };
        return update(confirming.target, patch, messages[confirming.kind]);
      }} />}
    {resetTarget && <PasswordResetConfirmModal target={resetTarget}
      onClose={() => setResetTarget(null)}
      onConfirm={() => sendPasswordReset(resetTarget)} />}
    {toast && <div className={`admin-toast is-${toast.tone}`} role="status" aria-live="polite">{toast.message}</div>}
    {data && <div className="data-table-wrap admin-users-table-wrap"><table className="data-table admin-users-table">
      <thead><tr><th>Người dùng</th><th>Vai trò</th><th>Trạng thái</th><th className="is-number">Credit</th><th className="is-number">Đã tạo</th><th>Ngày đăng ký</th><th>Đăng nhập gần nhất</th><th>Thao tác</th></tr></thead>
      <tbody>{data.items.map((item) => {
        const self = item.id === me?.id;
        return <tr key={item.id} className={item.is_active ? "" : "is-muted"}>
          <td data-label="Người dùng"><Link to={`/admin/users/${item.id}`}><strong>{item.full_name || "(chưa đặt tên)"}</strong></Link><br /><small>{item.email}</small></td>
          <td data-label="Vai trò"><span className={`admin-role-badge${item.role === "admin" ? " is-admin" : ""}`}>{item.role}</span></td>
          <td data-label="Trạng thái"><span className={`library-status ${item.is_active ? "status-completed" : "status-failed"}`}>{item.is_active ? "Hoạt động" : "Bị khóa"}</span></td>
          <td data-label="Credit" className="is-number">{item.credits_balance}</td>
          <td data-label="Đã tạo" className="is-number">{item.generation_count}</td>
          <td data-label="Ngày đăng ký">{formatDate(item.created_at)}</td>
          <td data-label="Đăng nhập gần nhất">{formatDate(item.last_login_at)}</td>
          <td className="admin-actions"><div className="admin-actions-inner">
            <button type="button" className="library-action" onClick={() => setAdjusting(item)}>± Credit</button>
            <UserActionMenu item={item} self={self}
              onRole={(target) => setConfirming({
                target,
                kind: target.role === "admin" ? "demote" : "promote",
              })}
              onReset={setResetTarget}
              onStatus={(target) => setConfirming({
                target,
                kind: target.is_active ? "ban" : "unban",
              })} />
          </div></td>
        </tr>;
      })}</tbody>
    </table></div>}
    {data && <div className="admin-pager">
      <button type="button" className="library-filter" disabled={page === 0} onClick={() => setPage(page - 1)}>← Trước</button>
      <span>Trang {page + 1}/{pages} · {data.total} người dùng</span>
      <button type="button" className="library-filter" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Sau →</button>
    </div>}
  </AdminShell>;
}

export function AdminUserDetail() {
  const { userId } = useParams();
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api(`/api/admin/users/${userId}/detail`)
      .then((result) => { if (active) setDetail(result); })
      .catch((requestError) => { if (active) setError(requestError.message); });
    return () => { active = false; };
  }, [userId]);

  if (error) return <AdminShell eyebrow="ADMINISTRATION / USERS" title="Chi tiết người dùng">
    <p className="login-error" role="alert">{error}</p>
  </AdminShell>;
  if (!detail) return <AdminShell eyebrow="ADMINISTRATION / USERS" title="Chi tiết người dùng">
    <p className="library-loading">Đang tải thông tin người dùng…</p>
  </AdminShell>;

  const displayName = detail.full_name || "(chưa đặt tên)";
  return <AdminShell eyebrow="ADMINISTRATION / USERS" title={displayName}>
    <Link className="admin-detail-back" to="/admin/users">← Quay lại danh sách người dùng</Link>
    <div className="admin-user-detail-grid">
      <section className="admin-detail-card">
        <span className="admin-modal-eyebrow">THÔNG TIN CƠ BẢN</span>
        <h2>{displayName}</h2>
        <p>{detail.email}</p>
        <dl>
          <div><dt>Vai trò</dt><dd>{detail.role === "admin" ? "ADMIN" : "USER"}</dd></div>
          <div><dt>Trạng thái</dt><dd>{detail.status === "BANNED" ? "Bị khóa" : "Hoạt động"}</dd></div>
          <div><dt>Ngày đăng ký</dt><dd>{formatDate(detail.created_at)}</dd></div>
          <div><dt>Đăng nhập gần nhất</dt><dd>{formatDate(detail.last_login_at)}</dd></div>
          <div><dt>Email xác thực</dt><dd>{detail.email_verified ? "Đã xác thực" : "Chưa xác thực"}</dd></div>
          <div><dt>Credit hiện tại</dt><dd>{detail.credits_balance}</dd></div>
        </dl>
        {detail.status === "BANNED" && <p className="admin-detail-ban">
          <strong>Lý do khóa:</strong> {detail.banned_reason || "Không có lý do"}<br />
          <small>{formatDate(detail.banned_at)}</small>
        </p>}
      </section>
      <section className="admin-detail-card">
        <span className="admin-modal-eyebrow">LỊCH SỬ CREDIT</span>
        <h2>{detail.credit_history.length} giao dịch</h2>
        {detail.credit_history.length === 0 ? <p className="site-hint">Chưa có giao dịch credit.</p> :
          <div className="admin-detail-list">{detail.credit_history.map((item, index) =>
            <div key={`${item.created_at}-${index}`}>
              <strong className={item.amount < 0 ? "is-negative" : "is-positive"}>
                {item.amount > 0 ? "+" : ""}{item.amount} credit
              </strong>
              <span>{item.reason}</span>
              <small>{formatDate(item.created_at)} · {item.balance_before ?? "—"} → {item.balance_after ?? "—"}</small>
            </div>
          )}</div>}
      </section>
    </div>
    <section className="admin-detail-section">
      <h2>Nội dung đã tạo</h2>
      {detail.generations.length === 0 ? <p className="site-hint">Người dùng chưa tạo nội dung.</p> :
        <div className="data-table-wrap"><table className="data-table">
          <thead><tr><th>Thời gian</th><th>Loại</th><th>Trạng thái</th><th>Credit</th><th>Prompt</th></tr></thead>
          <tbody>{detail.generations.map((item) => <tr key={item.id}>
            <td>{formatDate(item.created_at)}</td>
            <td>{TYPE_LABELS[item.type] || item.type}</td>
            <td>{item.status}</td>
            <td>{item.cost_credits}</td>
            <td className="admin-prompt-cell">{item.prompt}</td>
          </tr>)}</tbody>
        </table></div>}
    </section>
    <section className="admin-detail-section">
      <h2>Lịch sử thao tác admin liên quan</h2>
      {detail.admin_history.length === 0 ? <p className="site-hint">Chưa có thao tác admin.</p> :
        <div className="data-table-wrap"><table className="data-table">
          <thead><tr><th>Thời gian</th><th>Quản trị viên</th><th>Thao tác</th><th>Chi tiết</th></tr></thead>
          <tbody>{detail.admin_history.map((item) => <tr key={item.id}>
            <td>{formatDate(item.created_at)}</td>
            <td>{item.actor}</td>
            <td>{item.action}</td>
            <td><code>{JSON.stringify(item.metadata)}</code></td>
          </tr>)}</tbody>
        </table></div>}
    </section>
  </AdminShell>;
}

export function AdminPayments() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [status, setStatus] = useState(() => searchParams.get("status") || "");
  const [query, setQuery] = useState(() => searchParams.get("q") || "");
  const [startDate, setStartDate] = useState(() => searchParams.get("start_date") || "");
  const [endDate, setEndDate] = useState(() => searchParams.get("end_date") || "");
  const [data, setData] = useState(null);
  const [page, setPage] = useState(() => Math.max(0, Number(searchParams.get("page") || 0)));
  const [error, setError] = useState("");
  const [checkingId, setCheckingId] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const pageSize = 20;
  useEffect(() => {
    setData(null);
    const params = new URLSearchParams({ limit: String(pageSize), offset: String(page * pageSize) });
    if (status) params.set("status", status);
    if (query.trim()) params.set("q", query.trim());
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    api(`/api/admin/payments?${params}`)
      .then(setData)
      .catch((requestError) => setError(requestError.message));
  }, [status, query, startDate, endDate, page, refresh]);
  const items = data?.items;
  function syncUrl(next = {}) {
    const values = { status, q: query, start_date: startDate, end_date: endDate, page: String(page), ...next };
    const params = new URLSearchParams();
    Object.entries(values).forEach(([key, value]) => { if (value !== "" && value !== "0") params.set(key, value); });
    setSearchParams(params);
  }
  async function checkPayos(item) {
    setCheckingId(item.id); setError("");
    try {
      await api(`/api/admin/payments/${item.id}/check-payos`, { method: "POST" });
      setRefresh((value) => value + 1);
    } catch (requestError) { setError(requestError.message); } finally { setCheckingId(null); }
  }

  return <AdminShell eyebrow="ADMINISTRATION / PAYMENTS" title="Giao dịch thanh toán" className="admin-payments-page">
    <form className="admin-payment-filters" onSubmit={(event) => { event.preventDefault(); setPage(0); syncUrl({ q: query, start_date: startDate, end_date: endDate, page: "0" }); }}>
      <label>Tìm email hoặc mã cổng<input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="email, mã giao dịch…" /></label>
      <label>Từ ngày<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label>
      <label>Đến ngày<input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} /></label>
      <button className="btn primary" type="submit">Lọc</button>
    </form>
    <div className="library-filters">
      {[["", "Tất cả"], ["succeeded", "Thành công"], ["pending", "Đang chờ"], ["failed", "Thất bại"]].map(([value, label]) => (
        <button key={value || "all"} type="button" className={`library-filter${status === value ? " is-selected" : ""}`} onClick={() => { setPage(0); setStatus(value); syncUrl({ status: value, page: "0" }); }}>{label}</button>
      ))}
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
    <p className="admin-payment-total">Giao dịch thành công (không gồm thử nghiệm): <strong>{data?.successful_count || 0}</strong> · Tổng tiền: <strong>{vnd(data?.successful_total || 0)}</strong></p>
    {items?.length === 0 && <p className="site-hint">Không có giao dịch nào.</p>}
    {items?.length > 0 && <div className="data-table-wrap"><table className="data-table">
      <thead><tr><th>Thời gian</th><th>Người dùng</th><th>Gói</th><th className="is-number">Số tiền</th><th>Cổng</th><th>Mã cổng</th><th>Trạng thái</th><th></th></tr></thead>
      <tbody>{items.map((item) => {
        const [label, tone] = PAYMENT_STATUS[item.status] || [item.status, "queued"];
        return <tr key={item.id}>
          <td>{formatDate(item.created_at)}</td>
          <td>{item.email}</td>
          <td>{item.package} · {item.credits} credit</td>
          <td className="is-number">{vnd(item.amount)}</td>
          <td>{item.is_mock ? "Mock" : item.gateway}{item.is_mock && <span className="admin-payment-test-label">Thử nghiệm</span>}</td>
          <td><code>{item.gateway_transaction_id || item.gateway_reference || "—"}</code></td>
          <td><span className={`library-status status-${tone}`}>{label}</span></td>
          <td>{item.status === "pending" && item.gateway === "payos" && <button type="button" className="library-filter admin-payment-check" disabled={checkingId === item.id} onClick={() => checkPayos(item)}>{checkingId === item.id ? "Đang kiểm tra…" : "Kiểm tra với PayOS"}</button>}</td>
        </tr>;
      })}</tbody>
    </table></div>}
    <AdminPager page={page} total={data?.total} pageSize={pageSize} onPage={(nextPage) => { setPage(nextPage); syncUrl({ page: String(nextPage) }); }} />
  </AdminShell>;
}

function ContactReplyModal({ item, onClose, onSent }) {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  async function submit(event) {
    event.preventDefault(); setSaving(true); setError("");
    try {
      await api(`/api/admin/contacts/${item.id}/reply`, { method: "POST", body: JSON.stringify({ message }) });
      onSent();
    } catch (requestError) { setError(requestError.message); setSaving(false); }
  }
  useEffect(() => {
    const closeOnEscape = (event) => { if (event.key === "Escape" && !saving) onClose(); };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose, saving]);
  return <div className="admin-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !saving) onClose(); }}>
    <section className="admin-modal admin-contact-reply-modal" role="dialog" aria-modal="true" aria-labelledby="contact-reply-title">
      <button type="button" className="admin-modal-close" aria-label="Đóng" disabled={saving} onClick={onClose}>×</button>
      <span className="admin-modal-eyebrow">PHẢN HỒI LIÊN HỆ</span>
      <h2 id="contact-reply-title">Trả lời tin nhắn</h2>
      <div className="admin-reply-original"><strong>{item.subject}</strong><p>{item.message}</p><small>{item.name} · {item.email}</small></div>
      <form className="admin-modal-form" onSubmit={submit}>
        <label>Nội dung phản hồi<textarea autoFocus required maxLength={10000} rows={7} value={message} onChange={(event) => setMessage(event.target.value)} placeholder={`Xin chào ${item.name},\n\n`} /></label>
        <small className="admin-modal-hint">Email sẽ được gửi đến {item.email}. Tin nhắn được đánh dấu đã xử lý sau khi gửi thành công.</small>
        {error && <p className="login-error" role="alert">{error}</p>}
        <div className="admin-modal-actions"><button type="button" className="library-filter" disabled={saving} onClick={onClose}>Hủy</button><button type="submit" className="btn primary" disabled={saving || !message.trim()}>{saving ? "Đang gửi…" : "Gửi email phản hồi"}</button></div>
      </form>
    </section>
  </div>;
}

export function AdminContacts() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [filter, setFilter] = useState(() => searchParams.get("handled") === "true" ? "handled" : searchParams.get("handled") === "false" ? "unhandled" : "all");
  const [query, setQuery] = useState(() => searchParams.get("q") || "");
  const [data, setData] = useState(null);
  const [page, setPage] = useState(() => Math.max(0, Number(searchParams.get("page") || 0)));
  const [error, setError] = useState("");
  const [replying, setReplying] = useState(null);
  const [expanded, setExpanded] = useState({});
  const pageSize = 20;
  const handledQuery = filter === "all" ? null : filter === "handled";
  const load = useCallback(() => {
    const params = new URLSearchParams({ limit: String(pageSize), offset: String(page * pageSize) });
    if (handledQuery !== null) params.set("handled", String(handledQuery));
    if (query.trim()) params.set("q", query.trim());
    return api(`/api/admin/contacts?${params}`)
      .then(setData)
      .catch((requestError) => setError(requestError.message));
  }, [handledQuery, page, query]);
  useEffect(() => {
    setData(null);
    load();
  }, [load]);
  const items = data?.items;

  function updateFilter(nextFilter, nextQuery = query) {
    const params = new URLSearchParams();
    if (nextFilter === "handled") params.set("handled", "true");
    if (nextFilter === "unhandled") params.set("handled", "false");
    if (nextQuery.trim()) params.set("q", nextQuery.trim());
    setFilter(nextFilter);
    setQuery(nextQuery);
    setPage(0);
    setSearchParams(params);
  }

  async function mark(item, value) {
    setError("");
    try {
      await api(`/api/admin/contacts/${item.id}/handled`, { method: "POST", body: JSON.stringify({ handled: value }) });
      window.dispatchEvent(new Event("admin-contacts-updated"));
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  return <AdminShell eyebrow="ADMINISTRATION / CONTACTS" title={"Tin nh\u1eafn li\u00ean h\u1ec7"}>
    <div className="admin-contact-toolbar">
      <label className="admin-contact-search">{"T\u00ecm theo t\u00ean, email ho\u1eb7c ch\u1ee7 \u0111\u1ec1"}
        <input type="search" value={query} onChange={(event) => updateFilter(filter, event.target.value)} placeholder={"Nh\u1eadp t\u00ean, email ho\u1eb7c ch\u1ee7 \u0111\u1ec1"} />
      </label>
      <div className="library-filters">
        <button type="button" className={`library-filter${filter === "all" ? " is-selected" : ""}`} onClick={() => updateFilter("all")}>{"T\u1ea5t c\u1ea3"}</button>
        <button type="button" className={`library-filter${filter === "unhandled" ? " is-selected" : ""}`} onClick={() => updateFilter("unhandled")}>{"Ch\u01b0a x\u1eed l\u00fd"}</button>
        <button type="button" className={`library-filter${filter === "handled" ? " is-selected" : ""}`} onClick={() => updateFilter("handled")}>{"\u0110\u00e3 x\u1eed l\u00fd"}</button>
      </div>
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
    {items?.length === 0 && <p className="site-hint">{"Kh\u00f4ng c\u00f3 tin nh\u1eafn ph\u00f9 h\u1ee3p."}</p>}
    {items?.length > 0 && <div className="data-table-wrap">
      <table className="data-table admin-contact-table">
        <thead><tr><th>{"Th\u1eddi gian"}</th><th>{"Ng\u01b0\u1eddi g\u1eedi"}</th><th>{"Ch\u1ee7 \u0111\u1ec1 v\u00e0 n\u1ed9i dung"}</th><th>{"Tr\u1ea1ng th\u00e1i"}</th><th>{"Thao t\u00e1c"}</th></tr></thead>
        <tbody>{items.map((item) => (
          <tr key={item.id} className={item.handled_at ? "" : "is-unhandled"}>
            <td>{formatDate(item.created_at)}</td>
            <td><strong>{item.name}</strong><br /><small><a href={`mailto:${item.email}`}>{item.email}</a></small>
              <small className={`admin-contact-unverified${item.sender_verified ? " is-verified" : ""}`}>{item.sender_verified ? "Tài khoản đã xác thực" : "Chưa xác thực"}</small>
              {item.matched_user_id && <span className="admin-contact-account-links"><Link to={`/admin/users/${item.matched_user_id}`}>{"L\u1ecbch s\u1eed t\u1ea1o n\u1ed9i dung"}</Link><Link to={`/admin/payments?q=${encodeURIComponent(item.email)}`}>{"Giao d\u1ecbch"}</Link></span>}
            </td>
            <td className="admin-contact-content"><strong>{item.subject}</strong>{item.generation_id && <Link className="admin-contact-context-link" to={`/admin/generations?generation_id=${item.generation_id}`}>Mở lượt tạo đính kèm</Link>}{item.transaction_id && <Link className="admin-contact-context-link" to={`/admin/payments?q=${item.transaction_id}`}>Mở giao dịch đính kèm</Link>}<p className={expanded[item.id] ? "is-expanded" : ""}>{item.message}</p>
              <button type="button" className="admin-contact-expand" aria-expanded={Boolean(expanded[item.id])} onClick={() => setExpanded((current) => ({ ...current, [item.id]: !current[item.id] }))}>{expanded[item.id] ? "Thu g\u1ecdn" : "Xem \u0111\u1ea7y \u0111\u1ee7"}</button>
              {item.reply_message && <details className="admin-contact-reply-history"><summary>{"\u0110\u00e3 g\u1eedi ph\u1ea3n h\u1ed3i l\u00fac"} {formatDate(item.replied_at)}</summary><p>{item.reply_message}</p></details>}
            </td>
            <td><span className={`library-status ${item.handled_at ? "status-completed" : "status-queued"}`}>{item.handled_at ? "\u0110\u00e3 x\u1eed l\u00fd" : "Ch\u01b0a x\u1eed l\u00fd"}</span></td>
            <td className="admin-actions"><div className="admin-actions-inner">
              <button type="button" className="library-action" onClick={() => setReplying(item)}>{"Tr\u1ea3 l\u1eddi"}</button>
              <button type="button" className="library-action" onClick={() => mark(item, !item.handled_at)}>{item.handled_at ? "\u0110\u00e1nh d\u1ea5u ch\u01b0a x\u1eed l\u00fd" : "\u0110\u00e3 x\u1eed l\u00fd"}</button>
            </div></td>
          </tr>
        ))}</tbody>
      </table>
    </div>}
    <AdminPager page={page} total={data?.total} pageSize={pageSize} onPage={(nextPage) => { setPage(nextPage); const params = new URLSearchParams(searchParams); if (nextPage) params.set("page", String(nextPage)); else params.delete("page"); setSearchParams(params); }} />
    {replying && <ContactReplyModal item={replying} onClose={() => setReplying(null)} onSent={() => { setReplying(null); setError(""); window.dispatchEvent(new Event("admin-contacts-updated")); load(); }} />}
  </AdminShell>;
}

const POST_CATEGORIES = [["guide", "Hướng dẫn"], ["update", "Cập nhật"], ["news", "Tin tức"]];
const EMPTY_POST = { title: "", slug: "", excerpt: "", body: "", category: "guide", status: "draft", cover_image_url: "" };

function PostEditor({ post, onClose }) {
  const [values, setValues] = useState(post ? {
    title: post.title, slug: post.slug, excerpt: post.excerpt, body: post.body, category: post.category, status: post.status, cover_image_url: post.cover_image_url || "",
  } : EMPTY_POST);
  const [slugTouched, setSlugTouched] = useState(Boolean(post));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const set = (key) => (event) => setValues((current) => ({ ...current, [key]: event.target.value }));

  async function save(status) {
    setSaving(true);
    setError("");
    try {
      const body = JSON.stringify({ ...values, status });
      await (post
        ? api(`/api/admin/posts/${post.id}`, { method: "PUT", body })
        : api("/api/admin/posts", { method: "POST", body }));
      onClose(true);
    } catch (requestError) {
      setError(requestError.message);
      setSaving(false);
    }
  }

  return <div className="post-editor">
    <div className="post-editor-form">
      <label className="site-field"><span>Tiêu đề</span>
        <input value={values.title} maxLength={200} onChange={(event) => {
          const title = event.target.value;
          setValues((current) => ({ ...current, title, slug: slugTouched ? current.slug : slugify(title).slice(0, 120) }));
        }} />
      </label>
      <label className="site-field"><span>Đường dẫn (/news/...)</span>
        <input value={values.slug} maxLength={120} onChange={(event) => { setSlugTouched(true); setValues((current) => ({ ...current, slug: slugify(event.target.value).slice(0, 120) })); }} />
      </label>
      <label className="site-field"><span>Chuyên mục</span>
        <select value={values.category} onChange={set("category")}>
          {POST_CATEGORIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <label className="site-field"><span>Tóm tắt (hiện ở danh sách bài viết)</span>
        <textarea rows={2} maxLength={400} value={values.excerpt} onChange={set("excerpt")} />
      </label>
      <label className="site-field"><span>Đường dẫn ảnh bìa (tùy chọn)</span>
        <input type="url" maxLength={500} value={values.cover_image_url} onChange={set("cover_image_url")} placeholder="https://… hoặc /uploads/…" />
      </label>
      <label className="site-field"><span>Nội dung · dòng trống để tách đoạn, "## " cho tiêu đề, "- " cho gạch đầu dòng</span>
        <textarea rows={16} maxLength={50000} value={values.body} onChange={set("body")} />
      </label>
      {error && <p className="login-error" role="alert">{error}</p>}
      <div className="site-row-actions">
        <button type="button" className="btn primary" disabled={saving || !values.title.trim() || !values.body.trim() || !values.slug} onClick={() => save("published")}>
          {post?.status === "published" ? "Cập nhật bài đã đăng" : "Xuất bản"}
        </button>
        <button type="button" className="library-filter" disabled={saving || !values.title.trim() || !values.body.trim() || !values.slug} onClick={() => save("draft")}>
          {post?.status === "published" ? "Chuyển về bản nháp" : "Lưu nháp"}
        </button>
        <button type="button" className="library-filter" onClick={() => onClose(false)}>Hủy</button>
      </div>
    </div>
    <div className="post-editor-preview">
      <span className="section-eyebrow">XEM TRƯỚC</span>
      <h1>{values.title || "Tiêu đề bài viết"}</h1>
      {values.excerpt && <p className="post-lead">{values.excerpt}</p>}
      <PostBody body={values.body || "Nội dung sẽ hiển thị ở đây."} />
    </div>
  </div>;
}

export function AdminPosts() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [data, setData] = useState(null);
  const [page, setPage] = useState(0);
  const [editing, setEditing] = useState(null);
  const [error, setError] = useState("");
  const pageSize = 20;
  const search = searchParams.get("search") || "";
  const category = searchParams.get("category") || "";
  const status = searchParams.get("status") || "";
  const load = useCallback(() => {
    const params = new URLSearchParams({ limit: String(pageSize), offset: String(page * pageSize) });
    if (search) params.set("search", search);
    if (category) params.set("category", category);
    if (status) params.set("status", status);
    return api(`/api/admin/posts?${params}`).then(setData).catch((requestError) => setError(requestError.message));
  }, [page, search, category, status]);
  useEffect(() => {
    load();
  }, [load]);
  const items = data?.items;

  function updateFilter(key, value) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value); else next.delete(key);
    setPage(0);
    setSearchParams(next);
  }

  async function open(item) {
    try {
      setEditing(item ? await api(`/api/admin/posts/${item.id}`) : "new");
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function remove(item) {
    if (!window.confirm(`Xóa bài "${item.title}"? Không thể hoàn tác.`)) return;
    try {
      await api(`/api/admin/posts/${item.id}`, { method: "DELETE" });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  return <AdminShell eyebrow="ADMINISTRATION / POSTS" title="Tin tức & Hướng dẫn">
    {error && <p className="login-error" role="alert">{error}</p>}
    {editing
      ? <PostEditor key={editing === "new" ? "new" : editing.id} post={editing === "new" ? null : editing}
        onClose={(changed) => { setEditing(null); if (changed) load(); }} />
      : <>
        <div className="admin-post-filters">
          <label>{"T\u00ecm ti\u00eau \u0111\u1ec1"}<input type="search" value={search} onChange={(event) => updateFilter("search", event.target.value)} placeholder={"Nh\u1eadp ti\u00eau \u0111\u1ec1 b\u00e0i vi\u1ebft"} /></label>
          <label>{"Chuy\u00ean m\u1ee5c"}<select value={category} onChange={(event) => updateFilter("category", event.target.value)}><option value="">{"T\u1ea5t c\u1ea3 chuy\u00ean m\u1ee5c"}</option>{POST_CATEGORIES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          <label>{"Tr\u1ea1ng th\u00e1i"}<select value={status} onChange={(event) => updateFilter("status", event.target.value)}><option value="">{"T\u1ea5t c\u1ea3 tr\u1ea1ng th\u00e1i"}</option><option value="published">{"\u0110\u00e3 \u0111\u0103ng"}</option><option value="draft">{"B\u1ea3n nh\u00e1p"}</option></select></label>
        </div>
        <div className="site-row-actions admin-post-create"><button type="button" className="btn primary" onClick={() => open(null)}>＋ Viết bài mới</button></div>
        {items?.length === 0 && <p className="site-hint">Chưa có bài viết nào.</p>}
        {items?.length > 0 && <div className="data-table-wrap"><table className="data-table admin-posts-table">
          <thead><tr><th>Tiêu đề</th><th>Chuyên mục</th><th>Trạng thái</th><th>Ngày đăng</th><th>Thao tác</th></tr></thead>
          <tbody>{items.map((item) => (
            <tr key={item.id}>
              <td><strong>{item.title}</strong><br /><small>/news/{item.slug}</small></td>
              <td>{Object.fromEntries(POST_CATEGORIES)[item.category]}</td>
              <td><span className={`library-status status-${item.status === "published" ? "completed" : "queued"}`}>{item.status === "published" ? "Đã đăng" : "Nháp"}</span></td>
              <td>{formatDate(item.published_at)}</td>
              <td className="admin-post-action-cell">
                <div className="admin-actions admin-post-row-actions">
                  <button type="button" className="library-action" onClick={() => open(item)}>{"S\u1eeda"}</button>
                  {item.status === "published" && <a className="library-action" href={`/news/${item.slug}`} target="_blank" rel="noreferrer">{"Xem \u2197"}</a>}
                  <button type="button" className="library-action is-danger" onClick={() => remove(item)}>{"X\u00f3a"}</button>
                </div>
              </td>
            </tr>
          ))}</tbody>
        </table></div>}
        <AdminPager page={page} total={data?.total} pageSize={pageSize} onPage={setPage} />
      </>}
  </AdminShell>;
}
