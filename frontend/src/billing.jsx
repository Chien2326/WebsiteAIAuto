import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "./api.js";
import { useAuth } from "./auth-context.js";
import { useTitle } from "./content.jsx";

const vnd = (value) => `${Number(value).toLocaleString("vi-VN")}đ`;
const formatDate = (value) =>
  value ? new Date(value).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "";
const STATUS = {
  pending: ["Chờ thanh toán", "queued"],
  succeeded: ["Thành công", "completed"],
  failed: ["Không thành công", "failed"],
  canceled: ["Đã hủy", "failed"],
  refunded: ["Đã hoàn tiền", "failed"],
};
const GATEWAY_NAMES = { payos: "payOS", mock: "Thanh toán thử" };
const LEDGER_TYPES = {
  bonus: "Tặng khi đăng ký",
  topup: "Mua credit",
  spend_image: "Tạo ảnh",
  spend_video: "Tạo video",
  spend_website: "Tạo website",
  generation_refund: "Hoàn credit",
  adjustment: "Điều chỉnh bởi quản trị",
  subscription_credit: "Credit theo gói",
  refund: "Hoàn tiền",
};

function StatusBadge({ status }) {
  const [label, tone] = STATUS[status] || [status, "queued"];
  return <span className={`library-status status-${tone}`}>{label}</span>;
}

export function PricingPage() {
  const { user, config } = useAuth();
  const navigate = useNavigate();
  const [catalog, setCatalog] = useState(null);
  const [selected, setSelected] = useState("plus");
  const [method, setMethod] = useState("");
  const [paying, setPaying] = useState(false);
  const [error, setError] = useState("");
  const prices = config.credit_prices || { image_per_image: 3, video_per_video: 7, website: 10 };
  const freeCredits = 10;

  useEffect(() => {
    api("/api/billing/packages")
      .then((result) => {
        setCatalog(result);
        setMethod(result.methods[0]?.id || "");
      })
      .catch((requestError) => setError(requestError.message));
  }, []);

  async function checkout() {
    if (!user) {
      navigate("/login", { state: { from: "/pricing" } });
      return;
    }
    setPaying(true);
    setError("");
    try {
      const result = await api("/api/payments", {
        method: "POST",
        body: JSON.stringify({ package_id: selected, method }),
      });
      if (result.payment_url.startsWith("/")) navigate(result.payment_url);
      else window.location.assign(result.payment_url);
    } catch (requestError) {
      setError(requestError.message);
      setPaying(false);
    }
  }

  const chosen = catalog?.packages.find((item) => item.id === selected);

  return (
    <main className="pricing-page">
      <header className="pricing-heading">
        <span className="pricing-eyebrow">BẢNG GIÁ C9STUDIO</span>
        <h1>Mua credit, <span>dùng cho mọi công cụ.</span></h1>
        <p>Trả trước, không thuê bao, không tự gia hạn. Credit không hết hạn.</p>
        <span className="pricing-sample-note">
          1 ảnh = {prices.image_per_image} credit · 1 video = {prices.video_per_video} credit · 1 website = {prices.website} credit
        </span>
      </header>

      {error && <p className="login-error" role="alert">{error}</p>}
      {!catalog && !error && <p className="library-loading">Đang tải bảng giá…</p>}

      {catalog && <>
        <section className="pricing-grid pricing-grid-4" aria-label="Các gói credit">
          <article className="pricing-card pricing-current">
            <div className="pricing-plan-heading">
              <h2>Hiện tại</h2>
              <p>{freeCredits} credit miễn phí</p>
            </div>
            <div className="pricing-amount"><strong>Miễn phí</strong></div>
            <span className="pricing-current-label">Tài khoản dùng thử</span>
            <div className="pricing-divider" />
            <ul>
              <li><span aria-hidden="true">✓</span>≈ {Math.floor(freeCredits / prices.image_per_image)} ảnh</li>
              <li><span aria-hidden="true">✓</span>≈ {Math.floor(freeCredits / prices.video_per_video)} video</li>
              <li><span aria-hidden="true">✓</span>≈ {Math.floor(freeCredits / prices.website)} website</li>
            </ul>
          </article>
          {catalog.packages.filter((item) => item.id !== "starter").map((item) => (
            <article key={item.id} className={`pricing-card${item.featured ? " is-featured" : ""}${selected === item.id ? " is-selected" : ""}`}>
              {item.featured && <span className="pricing-popular">PHỔ BIẾN</span>}
              <div className="pricing-plan-heading">
                <h2>{item.name}</h2>
                <p>{item.credits} credit{item.bonus_percent > 0 && <span className="pricing-bonus-badge">+{item.bonus_percent}%</span>}</p>
              </div>
              <div className="pricing-amount"><strong>{vnd(item.price_vnd)}</strong></div>
              <button type="button" className={`pricing-select${selected === item.id ? " is-selected" : ""}`}
                aria-pressed={selected === item.id} onClick={() => setSelected(item.id)}>
                {selected === item.id ? "Đã chọn gói này" : "Chọn gói"}
              </button>
              <div className="pricing-divider" />
              <ul>
                <li><span aria-hidden="true">✓</span>≈ {Math.floor(item.credits / prices.image_per_image)} ảnh</li>
                <li><span aria-hidden="true">✓</span>≈ {Math.floor(item.credits / prices.video_per_video)} video</li>
                <li><span aria-hidden="true">✓</span>≈ {Math.floor(item.credits / prices.website)} website</li>
              </ul>
            </article>
          ))}
        </section>

        <section className="checkout-panel" aria-label="Thanh toán">
          {catalog.methods.length > 1 && <h2>Phương thức thanh toán</h2>}
          {catalog.methods.length === 0
            ? <p className="site-hint">Chưa có cổng thanh toán nào được cấu hình. Vui lòng <Link to="/contact">liên hệ</Link> để mua credit.</p>
            : catalog.methods.length === 1 ? null : <div className="checkout-methods" role="radiogroup" aria-label="Chọn phương thức">
              {catalog.methods.map((item) => (
                <button key={item.id} type="button" role="radio" aria-checked={method === item.id}
                  className={`checkout-method${method === item.id ? " is-selected" : ""}`} onClick={() => setMethod(item.id)}>
                  <strong>{item.name}</strong><span>{item.detail}</span>
                </button>
              ))}
            </div>}
          {chosen && catalog.methods.length > 0 && (
            <div className="pricing-next-step">
              <p>Gói <strong>{chosen.name}</strong> · {chosen.credits} credit · <strong>{vnd(chosen.price_vnd)}</strong></p>
              <button type="button" className="pricing-continue" disabled={paying || !method} onClick={checkout}>
                {paying ? "Đang chuyển tới cổng thanh toán…" : user ? "Thanh toán" : "Đăng nhập để mua"} <span aria-hidden="true">→</span>
              </button>
            </div>
          )}
        </section>
      </>}
      <p className="pricing-disclaimer">
        Credit được cộng tự động ngay khi cổng thanh toán xác nhận. Nếu gặp sự cố, hãy <Link to="/contact">liên hệ</Link> kèm mã giao dịch.
      </p>
    </main>
  );
}

export function PaymentResultPage() {
  const { id } = useParams();
  const { setCredits } = useAuth();
  const [payment, setPayment] = useState(null);
  const [error, setError] = useState("");
  const [checks, setChecks] = useState(0);

  useEffect(() => {
    let active = true;
    api(`/api/payments/${id}`)
      .then((result) => {
        if (!active) return;
        setPayment(result);
        if (result.status === "succeeded") {
          api("/api/auth/me").then((me) => setCredits(me.credits_balance)).catch(() => {});
        }
      })
      .catch((requestError) => active && setError(requestError.message));
    return () => {
      active = false;
    };
    // setCredits is recreated on every auth render; depending on it would loop.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, checks]);

  // The gateway's server notification can arrive a little after the user returns.
  useEffect(() => {
    if (payment?.status !== "pending" || checks >= 60) return undefined;
    const timer = window.setTimeout(() => setChecks((value) => value + 1), 3000);
    return () => window.clearTimeout(timer);
  }, [payment, checks]);

  return <section className="dashboard library-page payment-result">
    {error && <p className="login-error" role="alert">{error}</p>}
    {!payment && !error && <p className="library-loading">Đang kiểm tra giao dịch…</p>}
    {payment && <div className="payment-card">
      <div className={`payment-icon is-${payment.status}`} aria-hidden="true">
        {payment.status === "succeeded" ? "✓" : payment.status === "pending" ? "…" : "✕"}
      </div>
      <h1>
        {payment.status === "succeeded" && "Thanh toán thành công"}
        {payment.status === "pending" && "Đang chờ xác nhận thanh toán"}
        {!["succeeded", "pending"].includes(payment.status) && "Thanh toán không thành công"}
      </h1>
      <p>
        {payment.status === "succeeded" && `${payment.credits} credit đã được cộng vào tài khoản của bạn.`}
        {payment.status === "pending" && (checks >= 60
          ? "Chưa nhận được xác nhận từ cổng thanh toán. Nếu bạn đã bị trừ tiền, credit sẽ được cộng ngay khi có xác nhận; bạn có thể kiểm tra lại sau."
          : "Chúng tôi đang chờ cổng thanh toán xác nhận. Trang sẽ tự cập nhật.")}
        {!["succeeded", "pending"].includes(payment.status) && "Bạn chưa bị trừ tiền cho giao dịch này. Bạn có thể thử lại."}
      </p>
      <dl className="payment-details">
        <div><dt>Gói</dt><dd>{payment.package_name} · {payment.credits} credit</dd></div>
        <div><dt>Số tiền</dt><dd>{vnd(payment.amount)}</dd></div>
        <div><dt>Phương thức</dt><dd>{GATEWAY_NAMES[payment.gateway] || payment.gateway}</dd></div>
        <div><dt>Mã giao dịch</dt><dd><code>{payment.id}</code></dd></div>
        <div><dt>Thời gian</dt><dd>{formatDate(payment.created_at)}</dd></div>
      </dl>
      <div className="site-row-actions">
        {payment.status === "succeeded"
          ? <Link className="btn primary" to="/dashboard">Bắt đầu sáng tạo</Link>
          : <Link className="btn primary" to="/pricing">Chọn lại gói</Link>}
        <Link className="library-filter" to="/billing">Lịch sử giao dịch</Link>
      </div>
    </div>}
  </section>;
}

export function MockCheckoutPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [payment, setPayment] = useState(null);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  useEffect(() => {
    api(`/api/payments/${id}`).then(setPayment).catch((requestError) => setError(requestError.message));
  }, [id]);

  async function finish(paid) {
    setWorking(true);
    try {
      await api(`/api/payments/${id}/mock`, { method: "POST", body: JSON.stringify({ paid }) });
      navigate(`/payments/${id}`, { replace: true });
    } catch (requestError) {
      setError(requestError.message);
      setWorking(false);
    }
  }

  return <section className="dashboard library-page payment-result">
    <div className="payment-card">
      <span className="admin-eyebrow">CỔNG THANH TOÁN THỬ</span>
      <h1>Mô phỏng thanh toán</h1>
      <p>Trang này chỉ có ở môi trường phát triển để thử toàn bộ luồng mua credit. Không có tiền nào bị trừ.</p>
      {error && <p className="login-error" role="alert">{error}</p>}
      {payment && <>
        <dl className="payment-details">
          <div><dt>Gói</dt><dd>{payment.package_name} · {payment.credits} credit</dd></div>
          <div><dt>Số tiền</dt><dd>{vnd(payment.amount)}</dd></div>
          <div><dt>Trạng thái</dt><dd><StatusBadge status={payment.status} /></dd></div>
        </dl>
        {payment.status === "pending" && <div className="site-row-actions">
          <button type="button" className="btn primary" disabled={working} onClick={() => finish(true)}>Thanh toán thành công</button>
          <button type="button" className="library-filter" disabled={working} onClick={() => finish(false)}>Hủy thanh toán</button>
        </div>}
      </>}
    </div>
  </section>;
}

export function BillingPage() {
  useTitle("Credit & thanh toán");
  const { user } = useAuth();
  const [payments, setPayments] = useState(null);
  const [ledger, setLedger] = useState(null);
  const [ledgerVisible, setLedgerVisible] = useState(20);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api("/api/payments"), api("/api/credits/history")])
      .then(([paymentResult, ledgerResult]) => {
        setPayments(paymentResult.items);
        setLedger(ledgerResult.items);
      })
      .catch((requestError) => setError(requestError.message));
  }, []);

  const visibleLedger = ledger ? ledger.slice(0, ledgerVisible) : [];
  const remainingLedger = ledger ? Math.max(0, ledger.length - visibleLedger.length) : 0;

  return <section className="dashboard library-page">
    <div className="admin-page-heading">
      <div>
        <span className="admin-eyebrow">CREDIT & THANH TOÁN</span>
        <h1>{user?.credits_balance ?? 0} credit</h1>
        <p>Số dư hiện tại, lịch sử mua và sử dụng credit.</p>
      </div>
      <Link className="admin-back-link" to="/pricing">＋ Mua thêm credit</Link>
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}

    <h2 className="billing-heading">Giao dịch</h2>
    {payments?.length === 0 && <p className="site-hint">Bạn chưa mua credit lần nào.</p>}
    {payments?.length > 0 && <div className="data-table-wrap billing-payments-wrap"><table className="data-table billing-payments-table">
      <thead><tr><th>Thời gian</th><th>Gói</th><th>Số tiền</th><th>Phương thức</th><th>Trạng thái</th><th /></tr></thead>
      <tbody>{payments.map((item) => (
        <tr key={item.id}>
          <td data-label="Thời gian">{formatDate(item.created_at)}</td>
          <td data-label="Gói">{item.package_name} · {item.credits} credit</td>
          <td data-label="Số tiền">{vnd(item.amount)}</td>
          <td data-label="Phương thức">{GATEWAY_NAMES[item.gateway] || item.gateway}</td>
          <td data-label="Trạng thái"><StatusBadge status={item.status} /></td>
          <td data-label="Thao tác"><Link to={`/payments/${item.id}`}>Chi tiết</Link></td>
        </tr>
      ))}</tbody>
    </table></div>}

    <h2 className="billing-heading">Biến động credit</h2>
    {ledger?.length === 0 && <p className="site-hint">Chưa có biến động nào.</p>}
    {ledger?.length > 0 && <>
      <div className="data-table-wrap"><table className="data-table">
        <thead><tr><th>Thời gian</th><th>Loại</th><th className="is-number">Credit</th></tr></thead>
        <tbody>{visibleLedger.map((item) => (
          <tr key={item.id}>
            <td>{formatDate(item.created_at)}</td>
            <td>{LEDGER_TYPES[item.type] || item.type}</td>
            <td className={`is-number ${item.amount > 0 ? "is-positive" : "is-negative"}`}>{item.amount > 0 ? `+${item.amount}` : item.amount}</td>
          </tr>
        ))}</tbody>
      </table></div>
      {remainingLedger > 0 && (
        <div className="library-more">
          <button type="button" className="library-filter" onClick={() => setLedgerVisible((count) => count + 25)}>
            Xem thêm ({remainingLedger} dòng)
          </button>
        </div>
      )}
    </>}
  </section>;
}
