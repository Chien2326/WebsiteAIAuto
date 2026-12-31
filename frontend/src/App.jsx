import { useEffect, useRef, useState } from "react";
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { SESSION_EXPIRED_EVENT, api } from "./api.js";
import { AuthContext, useAuth } from "./auth-context.js";
import {
  AuthPage,
  ContactPage,
  Dashboard,
} from "./pages.jsx";
import {
  AdminContacts,
  AdminDashboard,
  AdminModulePlaceholder,
  AdminPayments,
  AdminPosts,
  AdminUserDetail,
  AdminUsers,
} from "./admin.jsx";
import { AccountPage, ForgotPasswordPage, ResetPasswordPage, VerifyEmailBanner, VerifyEmailPage } from "./account.jsx";
import { AboutPage, FaqPage, HomePage, NewsDetailPage, NewsListPage, PrivacyPage, TermsPage } from "./content.jsx";
import { BillingPage, MockCheckoutPage, PaymentResultPage, PricingPage } from "./billing.jsx";
import { ImageGenerator, VideoGenerator } from "./generators.jsx";
import { SitesPage, WebsiteBuilder } from "./website-builder.jsx";
import { LibraryPage } from "./library.jsx";
import { ChatWidget } from "./chat-widget.jsx";
import { ErrorPage, GlobalErrorHandler } from "./error-pages.jsx";

function AuthProvider({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [sessionError, setSessionError] = useState("");
  const [config, setConfig] = useState({
    registration_enabled: false,
    show_demo_accounts: false,
    credit_prices: null,
  });

  useEffect(() => {
    const clearUser = () => setUser(null);
    window.addEventListener(SESSION_EXPIRED_EVENT, clearUser);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, clearUser);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      api("/api/auth/me").catch((error) => {
        if (error.status === 401) return null;
        throw error;
      }),
      api("/api/config"),
    ])
      .then(([session, publicConfig]) => {
        if (!active) return;
        setUser(session);
        setConfig(publicConfig);
      })
      .catch(() => {
        if (active) setSessionError("Không thể kết nối máy chủ. Hãy kiểm tra backend rồi tải lại trang.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (isLoggingOut && !user && location.pathname === "/") {
      setIsLoggingOut(false);
    }
  }, [isLoggingOut, user, location.pathname]);

  const login = async (email, password) => {
    const signedInUser = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setIsLoggingOut(false);
    setUser(signedInUser);
    return signedInUser;
  };

  const register = async (payload) => {
    const newUser = await api("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setIsLoggingOut(false);
    setUser(newUser);
    return newUser;
  };

  const setCredits = (balance) => {
    if (typeof balance !== "number") return;
    setUser((current) => (current ? { ...current, credits_balance: balance } : current));
  };

  const logout = async () => {
    await api("/api/auth/logout", { method: "POST" });
    setIsLoggingOut(true);
    navigate("/", { replace: true });
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, setUser, setCredits, loading, isLoggingOut, sessionError, config, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

function Layout({ children }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef(null);
  const userMenuTriggerRef = useRef(null);

  async function handleLogout() {
    try {
      await logout();
    } catch (error) {
      window.alert(error.message);
    }
  }

  const active = (path) => (location.pathname === path || location.pathname.startsWith(`${path}/`)) ? "image-nav-link" : undefined;

  // Scroll to the top on navigation, like a normal multi-page site.
  useEffect(() => {
    window.scrollTo(0, 0);
    setMenuOpen(false);
    setUserMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!menuOpen) return undefined;
    const closeOnEscape = (event) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [menuOpen]);

  useEffect(() => {
    if (!userMenuOpen) return undefined;
    const closeOnOutsideClick = (event) => {
      if (!userMenuRef.current?.contains(event.target)) setUserMenuOpen(false);
    };
    const closeOnEscape = (event) => {
      if (event.key === "Escape") {
        setUserMenuOpen(false);
        userMenuTriggerRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", closeOnOutsideClick);
    window.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnOutsideClick);
      window.removeEventListener("keydown", closeOnEscape);
    };
  }, [userMenuOpen]);

  if (location.pathname === "/admin" || location.pathname.startsWith("/admin/")) {
    return <>{children}</>;
  }

  return (
    <>
      <a className="skip-link" href="#main-content">Bỏ qua đến nội dung chính</a>
      <header className="header">
        <Link className="logo" to="/" aria-label="C9Studio - Trang chủ">C9Studio</Link>
        <button
          className="nav-menu-button"
          type="button"
          aria-expanded={menuOpen}
          aria-controls="main-navigation"
          aria-label={menuOpen ? "Đóng menu" : "Mở menu"}
          onClick={() => setMenuOpen((open) => !open)}
        >
          <span aria-hidden="true">{menuOpen ? "×" : "☰"}</span>
        </button>
        {menuOpen && <button className="nav-menu-scrim" type="button" aria-label="Đóng menu điều hướng" onClick={() => setMenuOpen(false)} />}
        <nav id="main-navigation" className={`navbar${menuOpen ? " is-open" : ""}`} aria-label="Điều hướng chính" onClick={() => setMenuOpen(false)}>
          {user ? <>
            <Link className={active("/dashboard")} aria-current={location.pathname.startsWith("/dashboard") ? "page" : undefined} to="/dashboard">Trang chủ</Link>
            <Link className={active("/image")} aria-current={location.pathname.startsWith("/image") ? "page" : undefined} to="/image">Tạo ảnh</Link>
            <Link className={active("/video")} aria-current={location.pathname.startsWith("/video") ? "page" : undefined} to="/video">Tạo video</Link>
            <Link className={active("/website")} aria-current={location.pathname.startsWith("/website") ? "page" : undefined} to="/website">Tạo website</Link>
            <Link className={active("/library")} aria-current={location.pathname.startsWith("/library") ? "page" : undefined} to="/library">Thư viện</Link>
            <Link className={active("/news")} aria-current={location.pathname.startsWith("/news") ? "page" : undefined} to="/news">Tin tức</Link>
            {user.role === "admin" && <Link className={active("/admin")} aria-current={location.pathname.startsWith("/admin") ? "page" : undefined} to="/admin">Quản trị</Link>}
            {typeof user.credits_balance === "number" && (
              <Link className="nav-drawer-credit" to="/billing">◈ {user.credits_balance} credit</Link>
            )}
          </> : <>
            <Link className={active("/about")} aria-current={location.pathname.startsWith("/about") ? "page" : undefined} to="/about">Giới thiệu</Link>
            <Link className={active("/news")} aria-current={location.pathname.startsWith("/news") ? "page" : undefined} to="/news">Tin tức</Link>
            <Link className={active("/pricing")} aria-current={location.pathname.startsWith("/pricing") ? "page" : undefined} to="/pricing">Bảng giá</Link>
            <Link className={active("/faq")} aria-current={location.pathname.startsWith("/faq") ? "page" : undefined} to="/faq">Hỏi đáp</Link>
            <Link className={active("/contact")} aria-current={location.pathname.startsWith("/contact") ? "page" : undefined} to="/contact">Liên hệ</Link>
          </>}
          {!user && <>
              <Link to="/login">Đăng nhập</Link>
              <Link className="nav-register" to="/register">Đăng ký</Link>
          </>}
        </nav>
        {user && <div className="nav-user-menu" ref={userMenuRef}>
          <button
            ref={userMenuTriggerRef}
            className="nav-user-trigger"
            type="button"
            aria-haspopup="menu"
            aria-expanded={userMenuOpen}
            aria-controls="user-menu"
            aria-label={`Mở menu tài khoản ${user.full_name || user.email}`}
            onClick={() => setUserMenuOpen((open) => !open)}
          >
            <span className="nav-user-avatar" aria-hidden="true">
              {(user.full_name || user.email || "U")
                .trim()
                .split(/\s+/)
                .map((part) => part.charAt(0))
                .join("")
                .slice(0, 2)
                .toUpperCase()}
            </span>
            <span className="nav-user-name">{user.full_name || user.email}</span>
            <svg className="nav-user-chevron" viewBox="0 0 14 14" aria-hidden="true">
              <path d="m3.5 5.25 3.5 3.5 3.5-3.5" />
            </svg>
          </button>
          {userMenuOpen && <div id="user-menu" className="nav-user-dropdown" role="menu">
            <Link role="menuitem" to="/account" onClick={() => setUserMenuOpen(false)}>Cài đặt</Link>
            {typeof user.credits_balance === "number" && <Link className="nav-mobile-credit" role="menuitem" to="/billing" onClick={() => setUserMenuOpen(false)}>◈ {user.credits_balance} credit</Link>}
            <button role="menuitem" type="button" onClick={handleLogout}>Đăng xuất</button>
          </div>}
          {typeof user.credits_balance === "number" && (
            <Link className="nav-credits" to="/billing" title="Số credit còn lại · Lịch sử giao dịch">◈ {user.credits_balance} credit</Link>
          )}
        </div>}
      </header>
      <VerifyEmailBanner />
      <div id="main-content" tabIndex="-1">{children}</div>
      <footer className="site-footer">
        <div className="site-footer-grid">
          <div className="site-footer-brand">
            <Link className="logo" to="/">C9Studio</Link>
            <p>Tạo hình ảnh, video và website bằng trí tuệ nhân tạo, ngay bằng tiếng Việt.</p>
          </div>
          <nav aria-label="Sản phẩm">
            <strong>Sản phẩm</strong>
            <Link to={user ? "/image" : "/register"}>Tạo ảnh</Link>
            <Link to={user ? "/video" : "/register"}>Tạo video</Link>
            <Link to={user ? "/website" : "/register"}>Tạo website</Link>
            <Link to="/pricing">Bảng giá</Link>
          </nav>
          <nav aria-label="Tài nguyên">
            <strong>Tài nguyên</strong>
            <Link to="/news">Tin tức & Hướng dẫn</Link>
            <Link to="/faq">Câu hỏi thường gặp</Link>
            {user && <Link to="/billing">Credit & thanh toán</Link>}
          </nav>
          <nav aria-label="Về chúng tôi">
            <strong>C9Studio</strong>
            <Link to="/about">Giới thiệu</Link>
            <Link to="/contact">Liên hệ</Link>
            <Link to="/terms">Điều khoản sử dụng</Link>
            <Link to="/privacy">Chính sách bảo mật</Link>
          </nav>
        </div>
        <div className="site-footer-bottom">© {new Date().getFullYear()} C9Studio. Nội dung do AI tạo có thể chưa chính xác; hãy kiểm tra trước khi sử dụng.</div>
      </footer>
      {!location.pathname.startsWith("/admin") && <ChatWidget className={location.pathname === "/library" || location.pathname === "/billing" || location.pathname === "/sites" ? "is-library-inline" : location.pathname === "/news" || location.pathname.startsWith("/news/") ? "is-news-inline" : location.pathname === "/image" ? "is-image-inline" : location.pathname === "/video" ? "is-video-inline" : location.pathname === "/website" ? "is-website-inline" : location.pathname === "/contact" ? "is-contact-inline" : ""} />}
    </>
  );
}

function RequireUser({ children, admin = false }) {
  const { user, loading, isLoggingOut } = useAuth();
  const location = useLocation();
  if (loading) return <main className="dashboard"><p>Đang tải...</p></main>;
  if (!user) {
    if (isLoggingOut) return null;
    return <Navigate to="/401" replace state={{ from: location.pathname }} />;
  }
  if (admin && user.role !== "admin") return <Navigate to="/403" replace />;
  return children;
}

function AppRoutes() {
  const { loading, sessionError } = useAuth();
  if (loading) {
    return <main className="dashboard"><p>Đang kết nối C9Studio...</p></main>;
  }
  return (
    <Layout>
      {sessionError && <p className="login-error" role="alert">{sessionError}</p>}
      <GlobalErrorHandler>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="/contact" element={<ContactPage />} />
        <Route path="/dashboard" element={<RequireUser><Dashboard /></RequireUser>} />
        <Route path="/image" element={<RequireUser><ImageGenerator /></RequireUser>} />
        <Route path="/video" element={<RequireUser><VideoGenerator /></RequireUser>} />
        <Route path="/website" element={<RequireUser><WebsiteBuilder /></RequireUser>} />
        <Route path="/library" element={<RequireUser><LibraryPage /></RequireUser>} />
        <Route path="/sites" element={<RequireUser><SitesPage /></RequireUser>} />
        <Route path="/admin" element={<RequireUser admin><AdminDashboard /></RequireUser>} />
        <Route path="/admin/users" element={<RequireUser admin><AdminUsers /></RequireUser>} />
        <Route path="/admin/users/:userId" element={<RequireUser admin><AdminUserDetail /></RequireUser>} />
        <Route path="/admin/payments" element={<RequireUser admin><AdminPayments /></RequireUser>} />
        <Route path="/admin/contacts" element={<RequireUser admin><AdminContacts /></RequireUser>} />
        <Route path="/admin/posts" element={<RequireUser admin><AdminPosts /></RequireUser>} />
        <Route path="/admin/:module" element={<RequireUser admin><AdminModulePlaceholder /></RequireUser>} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/account" element={<RequireUser><AccountPage /></RequireUser>} />
        <Route path="/faq" element={<FaqPage />} />
        <Route path="/terms" element={<TermsPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/news" element={<NewsListPage />} />
        <Route path="/news/:slug" element={<NewsDetailPage />} />
        <Route path="/billing" element={<RequireUser><BillingPage /></RequireUser>} />
        <Route path="/payments/mock/:id" element={<RequireUser><MockCheckoutPage /></RequireUser>} />
        <Route path="/payments/:id" element={<RequireUser><PaymentResultPage /></RequireUser>} />
        <Route path="/401" element={<ErrorPage status={401} />} />
        <Route path="/403" element={<ErrorPage status={403} />} />
        <Route path="/500" element={<ErrorPage status={500} />} />
        <Route path="*" element={<ErrorPage status={404} />} />
      </Routes>
      </GlobalErrorHandler>
    </Layout>
  );
}

export default function App() {
  return <AuthProvider><AppRoutes /></AuthProvider>;
}
