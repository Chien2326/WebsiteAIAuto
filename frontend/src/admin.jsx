import { useCallback, useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { api } from "./api.js";
import { useAuth } from "./auth-context.js";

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

function AdminShell({ title, eyebrow, children }) {
  const tabs = [["/admin", "Tổng quan"], ["/admin/users", "Người dùng"], ["/admin/payments", "Giao dịch"], ["/admin/contacts", "Liên hệ"]];
  return <section className="dashboard admin-page">
    <div className="admin-page-heading">
      <div><span className="admin-eyebrow">{eyebrow}</span><h1>{title}</h1></div>
    </div>
    <nav className="library-filters" aria-label="Khu vực quản trị">
      {tabs.map(([to, label]) => (
        <NavLink key={to} to={to} end className={({ isActive }) => `library-filter${isActive ? " is-selected" : ""}`}>{label}</NavLink>
      ))}
    </nav>
    {children}
  </section>;
}

function Stat({ label, value, hint }) {
  return <div className="admin-stat"><span>{label}</span><strong>{value}</strong>{hint && <small>{hint}</small>}</div>;
}

export function AdminDashboard() {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api("/api/admin/summary").then(setSummary).catch((requestError) => setError(requestError.message));
  }, []);
  const max = Math.max(1, ...(summary?.daily_generations || []).map((day) => day.count));

  return <AdminShell eyebrow="ADMINISTRATION" title="Tổng quan hệ thống">
    {error && <p className="login-error" role="alert">{error}</p>}
    {!summary && !error && <p className="library-loading">Đang tải…</p>}
    {summary && <>
      <div className="admin-stats">
        <Stat label="Người dùng" value={summary.users.total} hint={`+${summary.users.new_7d} trong 7 ngày · ${summary.users.locked} bị khóa`} />
        <Stat label="Doanh thu 30 ngày" value={vnd(summary.revenue_30d)} hint={`${summary.payments_30d} giao dịch thành công`} />
        <Stat label="Thanh toán đang chờ" value={summary.pending_payments} />
        <Stat label="Liên hệ chưa xử lý" value={summary.open_contacts} />
      </div>
      <h2 className="billing-heading">Nội dung tạo trong 30 ngày</h2>
      <div className="admin-stats">
        {["image", "video", "website"].map((type) => {
          const data = summary.generations_30d[type] || { completed: 0, failed: 0, credits: 0 };
          return <Stat key={type} label={TYPE_LABELS[type]} value={data.completed}
            hint={`${data.failed} lỗi · ${data.credits} credit đã dùng`} />;
        })}
      </div>
      <h2 className="billing-heading">Lượt tạo thành công 14 ngày gần nhất</h2>
      <div className="admin-chart" role="img" aria-label="Biểu đồ lượt tạo theo ngày">
        {summary.daily_generations.map((day) => (
          <div key={day.day} className="admin-bar" title={`${day.day}: ${day.count}`}>
            <span style={{ height: `${(day.count / max) * 100}%` }} />
            <small>{day.day.slice(8)}</small>
          </div>
        ))}
      </div>
    </>}
  </AdminShell>;
}

function CreditAdjuster({ target, onDone }) {
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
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
      setSaving(false);
    }
  }
  return <form className="admin-inline-form" onSubmit={submit}>
    <strong>Điều chỉnh credit cho {target.email} (hiện có {target.credits_balance})</strong>
    <input type="number" required placeholder="Ví dụ: 50 hoặc -20" value={amount} onChange={(event) => setAmount(event.target.value)} />
    <input required maxLength={300} placeholder="Lý do (bắt buộc, được ghi vào sổ cái)" value={reason} onChange={(event) => setReason(event.target.value)} />
    <div className="site-row-actions">
      <button type="submit" className="btn primary" disabled={saving || !amount || Number(amount) === 0}>Xác nhận</button>
      <button type="button" className="library-filter" onClick={() => onDone(false)}>Hủy</button>
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
  </form>;
}

export function AdminUsers() {
  const { user: me } = useAuth();
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [adjusting, setAdjusting] = useState(null);
  const pageSize = 20;

  const load = useCallback(() => {
    const params = new URLSearchParams({ q: search, limit: String(pageSize), offset: String(page * pageSize) });
    return api(`/api/admin/users?${params}`).then(setData).catch((requestError) => setError(requestError.message));
  }, [search, page]);
  useEffect(() => {
    load();
  }, [load]);

  async function update(target, patch) {
    setError("");
    try {
      await api(`/api/admin/users/${target.id}`, { method: "PATCH", body: JSON.stringify(patch) });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / pageSize)) : 1;
  return <AdminShell eyebrow="ADMINISTRATION / USERS" title="Quản lý người dùng">
    <form className="admin-search" onSubmit={(event) => { event.preventDefault(); setPage(0); setSearch(query.trim()); }}>
      <input type="search" placeholder="Tìm theo email hoặc họ tên" value={query} onChange={(event) => setQuery(event.target.value)} />
      <button type="submit" className="library-filter">Tìm</button>
    </form>
    {error && <p className="login-error" role="alert">{error}</p>}
    {adjusting && <CreditAdjuster target={adjusting} onDone={(changed = true) => { setAdjusting(null); if (changed) load(); }} />}
    {data && <div className="data-table-wrap"><table className="data-table">
      <thead><tr><th>Người dùng</th><th>Vai trò</th><th className="is-number">Credit</th><th className="is-number">Đã tạo</th><th>Đăng nhập gần nhất</th><th>Thao tác</th></tr></thead>
      <tbody>{data.items.map((item) => {
        const self = item.id === me?.id;
        return <tr key={item.id} className={item.is_active ? "" : "is-muted"}>
          <td><strong>{item.full_name || "—"}</strong><br /><small>{item.email}</small></td>
          <td><span className={`admin-role-badge${item.role === "admin" ? " is-admin" : ""}`}>{item.role}</span>{!item.is_active && <span className="library-status status-failed"> Đã khóa</span>}</td>
          <td className="is-number">{item.credits_balance}</td>
          <td className="is-number">{item.generation_count}</td>
          <td>{formatDate(item.last_login_at)}</td>
          <td className="admin-actions">
            <button type="button" className="library-action" onClick={() => setAdjusting(item)}>± Credit</button>
            <button type="button" className="library-action" disabled={self}
              onClick={() => update(item, { role: item.role === "admin" ? "user" : "admin" })}>
              {item.role === "admin" ? "Bỏ quyền admin" : "Cấp quyền admin"}
            </button>
            <button type="button" className="library-action is-danger" disabled={self}
              onClick={() => (item.is_active ? window.confirm(`Khóa tài khoản ${item.email}? Người dùng sẽ bị đăng xuất ngay.`) : true)
                && update(item, { is_active: !item.is_active })}>
              {item.is_active ? "Khóa" : "Mở khóa"}
            </button>
          </td>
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

export function AdminPayments() {
  const [status, setStatus] = useState("");
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    setItems(null);
    api(`/api/admin/payments${status ? `?status=${status}` : ""}`)
      .then((result) => setItems(result.items))
      .catch((requestError) => setError(requestError.message));
  }, [status]);

  return <AdminShell eyebrow="ADMINISTRATION / PAYMENTS" title="Giao dịch thanh toán">
    <div className="library-filters">
      {[["", "Tất cả"], ["succeeded", "Thành công"], ["pending", "Đang chờ"], ["failed", "Thất bại"]].map(([value, label]) => (
        <button key={value || "all"} type="button" className={`library-filter${status === value ? " is-selected" : ""}`} onClick={() => setStatus(value)}>{label}</button>
      ))}
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
    {items?.length === 0 && <p className="site-hint">Không có giao dịch nào.</p>}
    {items?.length > 0 && <div className="data-table-wrap"><table className="data-table">
      <thead><tr><th>Thời gian</th><th>Người dùng</th><th>Gói</th><th className="is-number">Số tiền</th><th>Cổng</th><th>Mã cổng</th><th>Trạng thái</th></tr></thead>
      <tbody>{items.map((item) => {
        const [label, tone] = PAYMENT_STATUS[item.status] || [item.status, "queued"];
        return <tr key={item.id}>
          <td>{formatDate(item.created_at)}</td>
          <td>{item.email}</td>
          <td>{item.package} · {item.credits} credit</td>
          <td className="is-number">{vnd(item.amount)}</td>
          <td>{item.gateway}</td>
          <td><code>{item.gateway_transaction_id || "—"}</code></td>
          <td><span className={`library-status status-${tone}`}>{label}</span></td>
        </tr>;
      })}</tbody>
    </table></div>}
  </AdminShell>;
}

export function AdminContacts() {
  const [handled, setHandled] = useState(false);
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => api(`/api/admin/contacts?handled=${handled}`)
    .then((result) => setItems(result.items))
    .catch((requestError) => setError(requestError.message)), [handled]);
  useEffect(() => {
    setItems(null);
    load();
  }, [load]);

  async function mark(item, value) {
    try {
      await api(`/api/admin/contacts/${item.id}/handled`, { method: "POST", body: JSON.stringify({ handled: value }) });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  return <AdminShell eyebrow="ADMINISTRATION / CONTACTS" title="Tin nhắn liên hệ">
    <div className="library-filters">
      <button type="button" className={`library-filter${!handled ? " is-selected" : ""}`} onClick={() => setHandled(false)}>Chưa xử lý</button>
      <button type="button" className={`library-filter${handled ? " is-selected" : ""}`} onClick={() => setHandled(true)}>Đã xử lý</button>
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
    {items?.length === 0 && <p className="site-hint">Không có tin nhắn nào.</p>}
    <div className="admin-contacts">
      {items?.map((item) => (
        <article key={item.id} className="library-card admin-contact">
          <div className="library-card-body">
            <div className="library-card-meta"><strong>{item.subject}</strong><span className="library-date">{formatDate(item.created_at)}</span></div>
            <p className="library-details">{item.name} · <a href={`mailto:${item.email}?subject=${encodeURIComponent(`Re: ${item.subject}`)}`}>{item.email}</a></p>
            <p className="admin-contact-message">{item.message}</p>
            <div className="library-actions">
              <button type="button" className="library-action" onClick={() => mark(item, !handled)}>
                {handled ? "Đánh dấu chưa xử lý" : "✓ Đã xử lý"}
              </button>
            </div>
          </div>
        </article>
      ))}
    </div>
  </AdminShell>;
}
