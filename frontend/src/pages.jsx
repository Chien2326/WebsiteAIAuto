import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "./api.js";
import { useAuth } from "./auth-context.js";
import { useTitle } from "./content.jsx";

function PasswordVisibilityButton({ visible, inputId, onToggle }) {
  return <button
    type="button"
    className="password-visibility-toggle"
    aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
    aria-controls={inputId}
    aria-pressed={visible}
    onClick={onToggle}
  >
    <svg aria-hidden="true" viewBox="0 0 24 24">
      <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
      <circle cx="12" cy="12" r="3" />
      {!visible && <path d="m3 3 18 18" />}
    </svg>
  </button>;
}

export function AuthPage({ mode }) {
  const isRegister = mode === "register";
  const { user, config, login, register } = useAuth();
  const [values, setValues] = useState({ full_name: "", email: "", password: "", password_confirm: "", terms: false });
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const socialError = error;

  useEffect(() => {
    // Keep newly registered, unverified users on the registration flow so they
    // can enter the code sent to their inbox.
    if (user && !(location.pathname === "/register" && !user.email_verified)) {
      navigate(user.role === "admin" ? "/admin" : "/dashboard", { replace: true });
    }
  }, [user, navigate, location.pathname]);

  function update(event) {
    const { name, value, checked, type } = event.target;
    setValues((current) => ({ ...current, [name]: type === "checkbox" ? checked : value }));
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      if (isRegister) {
        await register(values);
        navigate("/verify-email", { replace: true });
      } else {
        const signedIn = await login(values.email, values.password);
        navigate(location.state?.from || (signedIn.role === "admin" ? "/admin" : "/dashboard"), { replace: true });
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className={isRegister ? "register-page" : "dashboard login-page"}>
      <div className={isRegister ? "register-card" : "login-card"}>
        <div className="login-brand-mark" aria-hidden="true">C9</div>
        <span className="login-eyebrow">{isRegister ? "BẮT ĐẦU SÁNG TẠO" : "CHÀO MỪNG TRỞ LẠI"}</span>
        <h1>{isRegister ? "Tạo tài khoản" : "Đăng nhập"}</h1>
        <p className="login-intro">
          {isRegister ? "Đăng ký để trải nghiệm các công cụ sáng tạo bằng AI." : "Đăng nhập để tiếp tục sáng tạo cùng C9Studio."}
        </p>
        {socialError && <p className="login-error" role="alert">{socialError}</p>}

        {isRegister && (
          <div className="form-notice" role="status">
            {config.registration_enabled
              ? "Tài khoản mới nhận 10 credit miễn phí sau khi xác thực email."
              : "Hãy cấu hình DATABASE_URL và khởi động lại backend để bật đăng ký tài khoản."}
          </div>
        )}

        <form className={isRegister ? "register-form" : "login-form"} onSubmit={submit}>
          {isRegister && <>
            <label htmlFor="register-name">Họ và tên</label>
            <input id="register-name" name="full_name" value={values.full_name} onChange={update} type="text" placeholder="Nguyễn Văn A" autoComplete="name" maxLength={100} required disabled={!config.registration_enabled || submitting} />
          </>}
          <label htmlFor="auth-email">Email</label>
          <input id="auth-email" name="email" value={values.email} onChange={update} type="email" placeholder="you@example.com" autoComplete={isRegister ? "email" : "username"} maxLength={255} required disabled={isRegister && (!config.registration_enabled || submitting)} />
          <div className="auth-label-row">
            <label htmlFor="auth-password">Mật khẩu</label>
            {!isRegister && <Link to="/forgot-password" className="auth-forgot">Quên mật khẩu?</Link>}
          </div>
          <div className="password-input-wrap">
            <input id="auth-password" name="password" value={values.password} onChange={update} type={passwordVisible ? "text" : "password"} placeholder={isRegister ? "Tối thiểu 8 ký tự" : "Nhập mật khẩu"} autoComplete={isRegister ? "new-password" : "current-password"} minLength={isRegister ? 8 : undefined} maxLength={128} required disabled={isRegister && (!config.registration_enabled || submitting)} />
            <PasswordVisibilityButton
              visible={passwordVisible}
              inputId="auth-password"
              onToggle={() => setPasswordVisible((visible) => !visible)}
            />
          </div>
          {isRegister && <>
            <label htmlFor="auth-password-confirm">Xác nhận mật khẩu</label>
            <input id="auth-password-confirm" name="password_confirm" value={values.password_confirm} onChange={update} type="password" placeholder="Nhập lại mật khẩu" autoComplete="new-password" minLength={8} maxLength={128} required disabled={!config.registration_enabled || submitting} />
            <label className="register-terms">
              <input name="terms" type="checkbox" checked={values.terms} onChange={update} required disabled={!config.registration_enabled || submitting} />
              <span>Tôi đồng ý với <Link to="/terms" target="_blank">điều khoản sử dụng</Link> và <Link to="/privacy" target="_blank">chính sách bảo mật</Link>.</span>
            </label>
          </>}
          <button className="btn primary login-submit" type="submit" disabled={submitting || (isRegister && !config.registration_enabled)}>
            {submitting ? "Đang xử lý..." : isRegister ? "Tạo tài khoản" : "Đăng nhập"} <span aria-hidden="true">→</span>
          </button>
        </form>

        <p className="register-login-link">
          {isRegister ? "Đã có tài khoản? " : "Chưa có tài khoản? "}
          <Link to={isRegister ? "/login" : "/register"}>{isRegister ? "Đăng nhập" : "Đăng ký"}</Link>
        </p>

        {!isRegister && config.show_demo_accounts && (
          <aside className="demo-accounts">
            <strong>Tài khoản thử nghiệm</strong>
            <p>Dùng các tài khoản này khi chạy ứng dụng local.</p>
            <div className="demo-account"><span className="demo-role demo-role-admin">ADMIN</span><code>admin@webai.test</code><code>DemoAdmin2026!</code></div>
            <div className="demo-account"><span className="demo-role">USER</span><code>user@webai.test</code><code>DemoUser2026!</code></div>
          </aside>
        )}
      </div>
    </section>
  );
}

export function Dashboard() {
  useTitle("Trang chủ");
  const tools = [
    { href: "/image", icon: "🎨", title: "Tạo hình ảnh", description: "Tạo hình ảnh từ prompt." },
    { href: "/video", icon: "🎬", title: "Tạo video", description: "Tạo video bằng AI." },
    { href: "/website", icon: "🌐", title: "Tạo website", description: "Tự động xây dựng website." },
    { href: "/library", icon: "🗂", title: "Thư viện", description: "Xem lại và tải về các tác phẩm đã tạo." },
    { href: "/sites", icon: "🚀", title: "Website của tôi", description: "Chỉnh sửa, xuất bản và tải về website đã lưu." },
    { href: "/billing", icon: "◈", title: "Credit & thanh toán", description: "Xem số dư, mua thêm credit và lịch sử giao dịch." },
  ];
  return (
    <section className="dashboard">
      <h1>Trang chủ</h1>
      <p>Chào mừng bạn đến với C9Studio.</p>
      <div className="tool-grid">
        {tools.map((tool) => <Link key={tool.href} to={tool.href} className="tool-card">
          <div className="tool-icon">{tool.icon}</div><h2>{tool.title}</h2><p>{tool.description}</p>
        </Link>)}
      </div>
    </section>
  );
}

export function ContactPage() {
  const { user } = useAuth();
  const [formState, setFormState] = useState({ type: "", message: "" });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [contactOptions, setContactOptions] = useState({ generations: [], transactions: [] });
  const [values, setValues] = useState(() => ({
    name: user?.full_name || "",
    email: user?.email || "",
    subject: "Khác",
    message: "",
    generation_id: "",
    transaction_id: "",
  }));
  const [companyWebsite, setCompanyWebsite] = useState("");

  useEffect(() => {
    setValues((current) => ({ ...current, name: user?.full_name || "", email: user?.email || "" }));
    if (!user) {
      setContactOptions({ generations: [], transactions: [] });
      return;
    }
    api("/api/contact/options").then(setContactOptions).catch(() => setContactOptions({ generations: [], transactions: [] }));
  }, [user]);

  function updateValue(key, value) {
    setValues((current) => ({
      ...current,
      [key]: value,
      ...(key === "subject" ? { generation_id: "", transaction_id: "" } : {}),
    }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (isSubmitting) return;

    setIsSubmitting(true);
    setFormState({ type: "", message: "" });
    try {
      await api("/api/contact", {
        method: "POST",
        body: JSON.stringify({
          ...values,
          email: user ? undefined : values.email,
          generation_id: values.generation_id || null,
          transaction_id: values.transaction_id || null,
          company_website: companyWebsite,
        }),
      });
      setValues({ name: user?.full_name || "", email: user?.email || "", subject: "Khác", message: "", generation_id: "", transaction_id: "" });
      setCompanyWebsite("");
      setFormState({ type: "success", message: "Tin nhắn đã được gửi thành công. Cảm ơn bạn đã liên hệ với C9Studio!" });
    } catch (error) {
      setFormState({ type: "error", message: error?.message || "Chưa gửi được tin nhắn. Vui lòng thử lại." });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <section className="contact-page">
      <div className="contact-heading">
        <span className="contact-eyebrow">KẾT NỐI VỚI CHÚNG TÔI</span>
        <h1>Bạn cần hỗ trợ?</h1>
        <p>Gửi lời nhắn cho đội ngũ C9Studio. Chúng tôi luôn sẵn sàng lắng nghe ý kiến của bạn.</p>
      </div>
      <div className="contact-layout">
        <aside className="contact-aside">
          <div className="contact-aside-icon" aria-hidden="true">✦</div><h2>Hỗ trợ C9Studio</h2>
          <div className="contact-detail"><span className="contact-detail-icon">◷</span><div><strong>Thời gian phản hồi dự kiến</strong><span>Trong 1 ngày làm việc</span></div></div>
          <div className="contact-detail"><span className="contact-detail-icon">?</span><div><strong>Câu hỏi thường gặp</strong><Link to="/faq">Xem câu trả lời phổ biến</Link></div></div>
          <div className="contact-detail"><span className="contact-detail-icon">₫</span><div><strong>Credit &amp; thanh toán</strong><Link to="/billing">Xem giao dịch và gói credit</Link></div></div>
          <div className="contact-decoration" aria-hidden="true" />
        </aside>
        <div className="contact-form-panel">
          <h2>Gửi lời nhắn</h2><p className="contact-form-intro">Điền thông tin bên dưới để liên hệ với chúng tôi.</p>
          {formState.message && (
            <div
              className={`form-notice${formState.type === "error" ? " is-error" : ""}`}
              role={formState.type === "error" ? "alert" : "status"}
              aria-live="polite"
            >
              {formState.message}
            </div>
          )}
          <form className="contact-form" onSubmit={handleSubmit} aria-busy={isSubmitting}>
            <div className="contact-honeypot" aria-hidden="true"><label htmlFor="contact-company-website">Website</label><input id="contact-company-website" name="company_website" value={companyWebsite} onChange={(event) => setCompanyWebsite(event.target.value)} tabIndex={-1} autoComplete="off" /></div>
            <div className="contact-form-row">
              <div className="contact-field"><label htmlFor="contact-name">Họ và tên</label><input id="contact-name" name="name" type="text" value={values.name} onChange={(event) => updateValue("name", event.target.value)} placeholder="Nguyễn Văn A" autoComplete="name" maxLength="100" required disabled={isSubmitting} /></div>
              <div className="contact-field"><label htmlFor="contact-email">Email</label><input id="contact-email" name="email" type="email" value={values.email} onChange={(event) => updateValue("email", event.target.value)} placeholder="you@example.com" autoComplete="email" maxLength="255" required={!user} readOnly={Boolean(user)} disabled={isSubmitting} /></div>
            </div>
            <div className="contact-field"><label htmlFor="contact-subject">Chủ đề</label><select id="contact-subject" name="subject" value={values.subject} onChange={(event) => updateValue("subject", event.target.value)} disabled={isSubmitting}><option>Lỗi tạo nội dung</option><option>Thanh toán &amp; credit</option><option>Tài khoản</option><option>Góp ý</option><option>Khác</option></select></div>
            {user && values.subject === "Lỗi tạo nội dung" && <div className="contact-field"><label htmlFor="contact-generation">Lượt tạo đính kèm (không bắt buộc)</label><select id="contact-generation" value={values.generation_id} onChange={(event) => updateValue("generation_id", event.target.value)} disabled={isSubmitting}><option value="">Không đính kèm</option>{contactOptions.generations.map((item) => <option key={item.id} value={item.id}>{({ image: "Ảnh", video: "Video", website: "Website" }[item.type] || item.type)} · {item.status} · {new Date(item.created_at).toLocaleString("vi-VN")}</option>)}</select></div>}
            {user && values.subject === "Thanh toán & credit" && <div className="contact-field"><label htmlFor="contact-transaction">Giao dịch đính kèm (không bắt buộc)</label><select id="contact-transaction" value={values.transaction_id} onChange={(event) => updateValue("transaction_id", event.target.value)} disabled={isSubmitting}><option value="">Không đính kèm</option>{contactOptions.transactions.map((item) => <option key={item.id} value={item.id}>{Number(item.amount).toLocaleString("vi-VN")} {item.currency} · {item.status} · {new Date(item.created_at).toLocaleString("vi-VN")}</option>)}</select></div>}
            <div className="contact-field"><label htmlFor="contact-message">Nội dung</label><textarea id="contact-message" name="message" rows="5" value={values.message} onChange={(event) => updateValue("message", event.target.value)} placeholder="Viết lời nhắn của bạn..." maxLength="5000" required disabled={isSubmitting} /><small className="contact-message-count" aria-live="polite">{values.message.length}/5000 ký tự</small></div>
            <button className="btn primary contact-submit" type="submit" disabled={isSubmitting}>{isSubmitting ? "Đang gửi..." : "Gửi tin nhắn"} <span aria-hidden="true">→</span></button>
          </form>
        </div>
      </div>
    </section>
  );
}
