import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, downloadFile } from "./api.js";
import { useAuth } from "./auth-context.js";
import { useTitle } from "./content.jsx";

function AuthCard({ eyebrow, title, intro, children }) {
  return <section className="dashboard login-page">
    <div className="login-card">
      <div className="login-brand-mark" aria-hidden="true">C9</div>
      <span className="login-eyebrow">{eyebrow}</span>
      <h1>{title}</h1>
      {intro && <p className="login-intro">{intro}</p>}
      {children}
    </div>
  </section>;
}

/** Shown at the top of every page while the signed-in account's email is unverified. */
export function VerifyEmailBanner() {
  const { user, setUser, config } = useAuth();
  const [state, setState] = useState("idle");
  const [message, setMessage] = useState("");
  const [code, setCode] = useState("");
  const [verifying, setVerifying] = useState(false);
  if (!user || user.email_verified || !config.require_email_verification) return null;

  async function verify(event) {
    event.preventDefault();
    setVerifying(true);
    setMessage("");
    try {
      await api("/api/auth/verify-email", { method: "POST", body: JSON.stringify({ token: code }) });
      const current = await api("/api/auth/me");
      setUser(current);
      setMessage("Email đã được xác thực.");
    } catch (error) {
      setMessage(error.message);
    } finally {
      setVerifying(false);
    }
  }

  async function resend() {
    setState("sending");
    try {
      const result = await api("/api/auth/resend-verification", { method: "POST" });
      setState("sent");
      setMessage(result.sent ? `Đã gửi lại email xác thực tới ${user.email}.` : "Email của bạn đã được xác thực.");
    } catch (error) {
      setState("idle");
      setMessage(error.message);
    }
  }

  return <div className="verify-banner" role="status">
    <span>✉ Nhập mã OTP gửi tới <strong>{user.email}</strong> để xác thực email.</span>
    <form className="verify-banner-form" onSubmit={verify}>
      <input aria-label="Mã OTP email" type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))} />
      <button type="submit" disabled={verifying || code.length !== 6}>{verifying ? "Đang xác thực…" : "Xác nhận OTP"}</button>
    </form>
    <button type="button" onClick={resend} disabled={state === "sending"}>{state === "sending" ? "Đang gửi…" : "Gửi lại mã"}</button>
    {message && <span className="verify-banner-note" role="status">{message}</span>}
  </div>;
}

export function VerifyEmailPage() {
  useTitle("Xác thực email");
  const [params] = useSearchParams();
  const { user, setUser } = useAuth();
  const [state, setState] = useState("checking");
  const [error, setError] = useState("");
  const [resendState, setResendState] = useState("");
  const [code, setCode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const started = useRef(false);

  useEffect(() => {
    // Tokens are single-use: never submit twice (React strict mode runs effects twice).
    if (started.current) return;
    started.current = true;
    const token = params.get("token");
    if (!token) {
      setState(user && !user.email_verified ? "enter_code" : "error");
      setError(user ? "" : "Vui lòng đăng nhập để nhập mã xác thực email.");
      return;
    }
    // The token is single-use; remove it from the address bar and browser history
    // as soon as the page has captured it.
    window.history.replaceState(window.history.state, "", window.location.pathname);
    api("/api/auth/verify-email", { method: "POST", body: JSON.stringify({ token }) })
      .then(() => {
        setState("done");
        return api("/api/auth/me").then(setUser).catch(() => {});
      })
      .catch((requestError) => {
        setState("error");
        setError(requestError.message);
      });
  }, [params, setUser, user]);

  async function submitCode(event) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api("/api/auth/verify-email", { method: "POST", body: JSON.stringify({ token: code }) });
      setState("done");
      await api("/api/auth/me").then(setUser).catch(() => {});
    } catch (requestError) {
      setError(requestError.message);
      setState("enter_code");
    } finally {
      setSubmitting(false);
    }
  }

  async function resend() {
    setResendState("sending");
    try {
      const result = await api("/api/auth/resend-verification", { method: "POST" });
      setResendState(result.sent ? `Đã gửi email xác thực tới ${user.email}.` : "Email của bạn đã được xác thực.");
      if (result.sent) setCode("");
    } catch (requestError) {
      setResendState(requestError.message);
    }
  }

  return <AuthCard eyebrow="XÁC THỰC EMAIL"
    title={state === "done" ? "Email đã được xác thực" : state === "enter_code" ? "Nhập mã xác thực" : state === "error" ? "Không thể xác thực" : "Đang xác thực…"}>
    {state === "enter_code" && <>
      <p className="login-intro">Chúng tôi đã gửi mã 6 chữ số tới <strong>{user?.email}</strong>. Mã có hiệu lực trong 10 phút.</p>
      <form className="login-form" onSubmit={submitCode}>
        {error && <p className="login-error" role="alert">{error}</p>}
        <label htmlFor="verify-code">Mã xác thực</label>
        <input id="verify-code" type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))} />
        <button className="btn primary login-submit" type="submit" disabled={submitting || code.length !== 6}>{submitting ? "Đang xác thực..." : "Xác nhận email"}</button>
        <button className="library-action" type="button" onClick={resend} disabled={resendState === "sending"}>{resendState === "sending" ? "Đang gửi..." : "Gửi lại mã"}</button>
        {resendState && resendState !== "sending" && <p className="form-notice" role="status">{resendState}</p>}
      </form>
    </>}
    {state === "done" && <>
      <p className="login-intro">Địa chỉ email đã được xác thực. Tài khoản của bạn đã sẵn sàng.</p>
      <Link className="btn primary login-submit" to={user ? "/dashboard" : "/login"}>{user ? "Bắt đầu sáng tạo" : "Đăng nhập"}</Link>
    </>}
    {state === "error" && <>
      <p className="login-error" role="alert">{error}</p>
      {user && !user.email_verified ? <>
        <button className="btn primary login-submit" type="button" onClick={resend} disabled={resendState === "sending"}>
          {resendState === "sending" ? "Đang gửi..." : "Gửi lại email xác thực"}
        </button>
        {resendState && resendState !== "sending" && <p className="form-notice" role="status">{resendState}</p>}
      </> : <Link className="btn primary login-submit" to={user ? "/account" : "/login"}>{user ? "Về tài khoản" : "Đăng nhập"}</Link>}
    </>}
  </AuthCard>;
}

export function ForgotPasswordPage() {
  useTitle("Quên mật khẩu");
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const result = await api("/api/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) });
      setSent(result.message);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }

  return <AuthCard eyebrow="KHÔI PHỤC TÀI KHOẢN" title="Quên mật khẩu"
    intro="Nhập email đã đăng ký, chúng tôi sẽ gửi liên kết để đặt mật khẩu mới.">
    {sent ? <div className="form-notice" role="status">{sent}</div> : <form className="login-form" onSubmit={submit}>
      {error && <p className="login-error" role="alert">{error}</p>}
      <label htmlFor="forgot-email">Email</label>
      <input id="forgot-email" type="email" autoComplete="email" required maxLength={255} value={email} onChange={(event) => setEmail(event.target.value)} />
      <button className="btn primary login-submit" type="submit" disabled={submitting}>{submitting ? "Đang gửi…" : "Gửi liên kết"}</button>
    </form>}
    <p className="register-login-link"><Link to="/login">← Quay lại đăng nhập</Link></p>
  </AuthCard>;
}

export function ResetPasswordPage() {
  useTitle("Đặt mật khẩu mới");
  const [params] = useSearchParams();
  const { setUser } = useAuth();
  const [values, setValues] = useState({ new_password: "", new_password_confirm: "" });
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const token = params.get("token") || "";

  async function submit(event) {
    event.preventDefault();
    if (values.new_password !== values.new_password_confirm) {
      setError("Mật khẩu xác nhận không khớp.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      await api("/api/auth/reset-password", { method: "POST", body: JSON.stringify({ token, ...values }) });
      setUser(null);
      setDone(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }

  return <AuthCard eyebrow="KHÔI PHỤC TÀI KHOẢN" title={done ? "Đã đặt mật khẩu mới" : "Đặt mật khẩu mới"}
    intro={done ? "Mọi thiết bị đã được đăng xuất. Hãy đăng nhập lại bằng mật khẩu mới." : "Mật khẩu tối thiểu 8 ký tự."}>
    {done ? <Link className="btn primary login-submit" to="/login">Đăng nhập</Link> : <form className="login-form" onSubmit={submit}>
      {!token && <p className="login-error" role="alert">Liên kết không đầy đủ. Vui lòng mở lại liên kết trong email.</p>}
      {error && <p className="login-error" role="alert">{error}</p>}
      <label htmlFor="reset-password">Mật khẩu mới</label>
      <input id="reset-password" type="password" autoComplete="new-password" required minLength={8} maxLength={128}
        value={values.new_password} onChange={(event) => setValues({ ...values, new_password: event.target.value })} />
      <label htmlFor="reset-password-confirm">Xác nhận mật khẩu mới</label>
      <input id="reset-password-confirm" type="password" autoComplete="new-password" required minLength={8} maxLength={128}
        value={values.new_password_confirm} onChange={(event) => setValues({ ...values, new_password_confirm: event.target.value })} />
      <button className="btn primary login-submit" type="submit" disabled={submitting || !token}>{submitting ? "Đang lưu…" : "Lưu mật khẩu mới"}</button>
    </form>}
  </AuthCard>;
}

function Panel({ title, children, danger = false, id }) {
  return <section id={id} className={`account-panel${danger ? " is-danger" : ""}`}><h2>{title}</h2>{children}</section>;
}

function Notice({ state }) {
  if (!state?.message) return null;
  return <p className={state.error ? "login-error" : "form-notice"} role={state.error ? "alert" : "status"}>{state.message}</p>;
}

function PasswordField({ id, label, value, onChange, autoComplete, required = true, error }) {
  const [visible, setVisible] = useState(false);
  return <label className={`site-field${error ? " is-invalid" : ""}`} htmlFor={id}>
    <span>{label}</span>
    <div className="account-password-wrap">
      <input
        id={id}
        type={visible ? "text" : "password"}
        autoComplete={autoComplete}
        required={required}
        minLength={autoComplete === "new-password" ? 8 : undefined}
        maxLength={128}
        value={value}
        aria-describedby={error ? `${id}-error` : undefined}
        aria-invalid={error ? "true" : undefined}
        onChange={onChange}
      />
      <button
        type="button"
        className="password-visibility-toggle"
        aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
        aria-controls={id}
        aria-pressed={visible}
        onClick={() => setVisible((current) => !current)}
      >{visible ? "Ẩn" : "Hiện"}</button>
    </div>
    {error && <small id={`${id}-error`} className="account-field-error">{error}</small>}
  </label>;
}

function DeleteAccountModal({ hasPassword, busy, errorState, onClose, onConfirm }) {
  const dialogRef = useRef(null);
  const confirmTextRef = useRef(null);
  const [confirmText, setConfirmText] = useState("");
  const [password, setPassword] = useState("");
  const normalizedConfirmText = confirmText.trim().normalize("NFC");
  const canConfirm = normalizedConfirmText === "XÓA" && (!hasPassword || password.length > 0);

  useEffect(() => {
    confirmTextRef.current?.focus();
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = [...dialogRef.current.querySelectorAll(
        'button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])',
      )];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  return <div className="account-modal-backdrop" onMouseDown={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}>
    <section
      ref={dialogRef}
      className="account-modal"
      role="dialog"
      aria-modal="true"
      aria-labelledby="delete-account-title"
      aria-describedby="delete-account-description"
    >
      <button type="button" className="account-modal-close" aria-label="Đóng" onClick={onClose}>×</button>
      <span className="account-modal-eyebrow">XÓA TÀI KHOẢN</span>
      <h2 id="delete-account-title">Xác nhận xóa tài khoản</h2>
      <p id="delete-account-description">Thao tác này không thể hoàn tác. Toàn bộ ảnh, video và website sẽ bị xóa; số credit còn lại sẽ mất.</p>
      <form className="account-modal-form" onSubmit={(event) => {
        event.preventDefault();
        if (canConfirm) onConfirm({ confirm_text: normalizedConfirmText, password });
      }}>
        <label className="site-field"><span>Gõ XÓA để xác nhận</span>
          <input
            ref={confirmTextRef}
            value={confirmText}
            required
            maxLength={20}
            autoComplete="off"
            onChange={(event) => setConfirmText(event.target.value)}
          /></label>
        {hasPassword && <label className="site-field"><span>Mật khẩu hiện tại</span>
          <input
            type="password"
            value={password}
            required
            maxLength={128}
            autoComplete="current-password"
            onChange={(event) => setPassword(event.target.value)}
          /></label>}
        <Notice state={errorState} />
        <div className="account-modal-actions">
          <button type="button" className="library-filter" onClick={onClose}>Hủy</button>
          <button type="submit" className="btn danger" disabled={busy || !canConfirm}>
            {busy ? "Đang xóa…" : "Xóa vĩnh viễn tài khoản"}
          </button>
        </div>
      </form>
    </section>
  </div>;
}

export function AccountPage() {
  useTitle("Tài khoản");
  const { setUser, setCredits } = useAuth();
  const navigate = useNavigate();
  const [info, setInfo] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [name, setName] = useState("");
  const [profileState, setProfileState] = useState(null);
  const [passwords, setPasswords] = useState({ current_password: "", new_password: "", new_password_confirm: "" });
  const [passwordState, setPasswordState] = useState(null);
  const [sessionState, setSessionState] = useState(null);
  const [verifyState, setVerifyState] = useState(null);
  const [deleteState, setDeleteState] = useState(null);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [busy, setBusy] = useState("");
  const deleteTriggerRef = useRef(null);
  const [activeSection, setActiveSection] = useState(() => window.location.hash || "#ho-so");
  const passwordFormValid = (
    (!info?.has_password || passwords.current_password.length > 0)
    && passwords.new_password.length >= 8
    && passwords.new_password === passwords.new_password_confirm
  );

  const load = () => api("/api/account").then((result) => {
    setInfo(result);
    setName(result.full_name);
    setCredits(result.credits_balance);
  }).catch((error) => setLoadError(error.message));
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    const syncHash = () => {
      const hash = window.location.hash || "#ho-so";
      setActiveSection(hash);
      requestAnimationFrame(() => document.querySelector(hash)?.scrollIntoView({ behavior: "smooth", block: "start" }));
    };
    window.addEventListener("hashchange", syncHash);
    syncHash();
    return () => window.removeEventListener("hashchange", syncHash);
  }, []);

  useEffect(() => {
    if (!info) return undefined;
    const ids = ["#ho-so", "#bao-mat", "#du-lieu"];
    const onScroll = () => {
      let current = ids[0];
      for (const id of ids) {
        const el = document.querySelector(id);
        if (el && el.getBoundingClientRect().top <= 160) current = id;
      }
      setActiveSection(current);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => window.removeEventListener("scroll", onScroll);
  }, [info]);

  async function run(key, setState, action, success) {
    setBusy(key);
    setState(null);
    try {
      await action();
      setState({ message: success });
      return true;
    } catch (error) {
      setState({ error: true, message: error.message });
      return false;
    } finally {
      setBusy("");
    }
  }

  function closeDeleteModal() {
    setDeleteModalOpen(false);
    requestAnimationFrame(() => deleteTriggerRef.current?.focus());
  }

  async function confirmDelete({ confirm_text, password }) {
    const success = await run("delete", setDeleteState, async () => {
      await api("/api/account/delete", {
        method: "POST",
        body: JSON.stringify({
          confirm_email: info.email,
          confirm_text,
          password: info.has_password ? password : null,
        }),
      });
      setUser(null);
      navigate("/", { replace: true });
    }, "");
    if (success) closeDeleteModal();
  }

  if (loadError) return <section className="dashboard"><p className="login-error" role="alert">{loadError}</p></section>;
  if (!info) return <section className="dashboard"><p className="library-loading">Đang tải…</p></section>;

  return <section className="dashboard account-page">
    <div className="admin-page-heading">
      <div><span className="admin-eyebrow">TÀI KHOẢN</span><h1>Cài đặt tài khoản</h1>
        <p>Quản lý thông tin cá nhân, bảo mật và dữ liệu của bạn.</p></div>
    </div>
    <div className="account-layout">
      <nav className="account-nav" aria-label="Mục cài đặt tài khoản">
        {[["#ho-so", "Hồ sơ"], ["#bao-mat", "Bảo mật"], ["#du-lieu", "Dữ liệu & quyền riêng tư"]].map(([hash, label]) =>
          <a key={hash} href={hash} className={activeSection === hash ? "is-active" : ""} aria-current={activeSection === hash ? "page" : undefined}>{label}</a>
        )}
      </nav>
      <div className="account-content">
    <section id="ho-so" className="account-section">
      <div className="account-profile-summary">
        <div className="account-avatar" aria-hidden="true">{(info.full_name || info.email || "C").trim().split(/\s+/).map((part) => part.charAt(0)).join("").slice(0, 2).toUpperCase()}</div>
        <div><strong>{info.full_name || "Chưa đặt tên"}</strong><span>Thành viên từ {new Date(info.created_at).toLocaleDateString("vi-VN")}</span></div>
        <div className="account-credit"><strong>{info.credits_balance} credit</strong><Link className="btn secondary" to="/billing">Nạp credit</Link></div>
      </div>
      <Panel title="Thông tin cá nhân">
      <form className="account-form" onSubmit={(event) => {
        event.preventDefault();
        run("profile", setProfileState, async () => {
          await api("/api/account", { method: "PATCH", body: JSON.stringify({ full_name: name }) });
          setUser((current) => (current ? { ...current, full_name: name.trim() } : current));
        }, "Đã lưu họ tên.");
      }}>
        <label className="site-field"><span>Họ và tên</span>
          <input value={name} maxLength={100} required onChange={(event) => setName(event.target.value)} /></label>
        <div className="site-field"><span>Email</span>
          <div className="account-email">
            <strong>{info.email}</strong>
            {info.email_verified
              ? <span className="library-status status-completed">Đã xác thực</span>
              : <>
                <span className="library-status status-queued">Chưa xác thực</span>
                <button type="button" className="library-action" disabled={busy === "verify"} onClick={() => run("verify", setVerifyState,
                  () => api("/api/auth/resend-verification", { method: "POST" }), `Đã gửi email xác thực tới ${info.email}.`)}>Gửi lại email</button>
              </>}
          </div>
        </div>
        <Notice state={verifyState} />
        <Notice state={profileState} />
        <div><button type="submit" className="btn primary" disabled={busy === "profile" || !name.trim() || name.trim() === info.full_name}>Lưu thay đổi</button></div>
      </form>
      </Panel>
    </section>

    <section id="bao-mat" className="account-section">
    <Panel title={info.has_password ? "Đổi mật khẩu" : "Tạo mật khẩu"}>
      {!info.has_password && <p className="site-hint">Tài khoản của bạn không có mật khẩu. Tạo mật khẩu để đăng nhập bằng email.</p>}
      <form className="account-form" onSubmit={(event) => {
        event.preventDefault();
        if (passwords.new_password !== passwords.new_password_confirm) {
          setPasswordState({ error: true, message: "Mật khẩu xác nhận không khớp." });
          return;
        }
        run("password", setPasswordState, async () => {
          await api("/api/account/password", {
            method: "POST",
            body: JSON.stringify({ ...passwords, current_password: info.has_password ? passwords.current_password : null }),
          });
          setPasswords({ current_password: "", new_password: "", new_password_confirm: "" });
          setInfo({ ...info, has_password: true });
        }, "Đã đổi mật khẩu. Các thiết bị khác đã được đăng xuất.");
      }}>
        {info.has_password && <PasswordField id="account-current-password" label="Mật khẩu hiện tại" autoComplete="current-password" value={passwords.current_password}
          onChange={(event) => setPasswords({ ...passwords, current_password: event.target.value })} />}
        <PasswordField id="account-new-password" label="Mật khẩu mới (tối thiểu 8 ký tự)" autoComplete="new-password" value={passwords.new_password}
          onChange={(event) => setPasswords({ ...passwords, new_password: event.target.value })} />
        <PasswordField id="account-new-password-confirm" label="Xác nhận mật khẩu mới" autoComplete="new-password" value={passwords.new_password_confirm}
          error={passwords.new_password_confirm && passwords.new_password !== passwords.new_password_confirm ? "Mật khẩu xác nhận không khớp." : ""}
          onChange={(event) => setPasswords({ ...passwords, new_password_confirm: event.target.value })} />
        <Notice state={passwordState} />
        <div><button type="submit" className="btn primary" disabled={busy === "password" || !passwordFormValid}>{info.has_password ? "Đổi mật khẩu" : "Tạo mật khẩu"}</button></div>
      </form>
    </Panel>

    <Panel title="Phiên đăng nhập">
      <p className="site-hint">Nghi ngờ ai đó đang dùng tài khoản của bạn? Đăng xuất khỏi mọi thiết bị khác; thiết bị này vẫn đăng nhập.</p>
      <Notice state={sessionState} />
      <button type="button" className="library-filter" disabled={busy === "sessions"} onClick={() => run("sessions", setSessionState,
        () => api("/api/account/sign-out-everywhere", { method: "POST" }), "Đã đăng xuất khỏi mọi thiết bị khác.")}>Đăng xuất mọi thiết bị khác</button>
    </Panel>
    </section>

    <section id="du-lieu" className="account-section">
    <Panel title="Dữ liệu của bạn">
      <p className="site-hint">Tải về toàn bộ thông tin chúng tôi lưu về bạn: hồ sơ, lịch sử tạo nội dung, website, giao dịch và biến động credit (định dạng JSON).</p>
      <button type="button" className="library-filter" disabled={busy === "export"} onClick={() => run("export", () => {},
        () => downloadFile("/api/account/export", "c9studio-du-lieu-cua-toi.json"), "")}>↓ Tải dữ liệu của tôi</button>
    </Panel>
    </section>
      </div>
    </div>

    <Panel title="Xóa tài khoản" danger>
      <p className="site-hint">Thao tác này <strong>không thể hoàn tác</strong>. Toàn bộ ảnh, video và website (kể cả website đang xuất bản) sẽ bị xóa; số credit còn lại sẽ mất. Lịch sử giao dịch được giữ ở dạng ẩn danh để phục vụ đối soát kế toán.</p>
      <button
        ref={deleteTriggerRef}
        type="button"
        className="btn danger"
        onClick={() => {
          setDeleteState(null);
          setDeleteModalOpen(true);
        }}
      >Xóa tài khoản…</button>
    </Panel>
    {deleteModalOpen && <DeleteAccountModal
      hasPassword={info.has_password}
      busy={busy === "delete"}
      errorState={deleteState}
      onClose={closeDeleteModal}
      onConfirm={confirmDelete}
    />}
  </section>;
}
