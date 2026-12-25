import { Component, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "./auth-context.js";

const ERROR_PAGE_DATA = {
  401: {
    eyebrow: "401 · CHƯA ĐĂNG NHẬP",
    title: "Bạn cần đăng nhập",
    description: "Phiên đăng nhập của bạn đã hết hạn hoặc chưa được xác thực.",
    action: "Đăng nhập",
    to: "/login",
  },
  403: {
    eyebrow: "403 · KHÔNG CÓ QUYỀN",
    title: "Bạn không có quyền truy cập",
    description: "Trang này chỉ dành cho tài khoản có quyền phù hợp.",
    action: "Về trang chủ",
    to: "/",
  },
  404: {
    eyebrow: "404 · KHÔNG TÌM THẤY",
    title: "Trang này không tồn tại",
    description: "Có thể đường dẫn đã thay đổi hoặc trang đã được dời sang địa chỉ khác.",
    action: "Về trang chủ",
    to: "/",
  },
  500: {
    eyebrow: "500 · LỖI HỆ THỐNG",
    title: "Hệ thống đang gặp sự cố",
    description: "Chúng tôi chưa thể hoàn tất yêu cầu. Hãy thử lại sau giây lát.",
    action: "Thử lại",
    retry: true,
  },
};

export function ErrorPage({ status = 500 }) {
  const auth = useAuth();
  const user = auth?.user;
  const data = ERROR_PAGE_DATA[status] || ERROR_PAGE_DATA[500];
  const target = data.to === "/" && user ? "/dashboard" : data.to;
  return <main className="error-page">
    <section className="error-page-card">
      <span className="error-page-code" aria-hidden="true">{status}</span>
      <span className="error-page-eyebrow">{data.eyebrow}</span>
      <h1>{data.title}</h1>
      <p>{data.description}</p>
      {data.retry
        ? <button type="button" className="btn primary" onClick={() => window.location.reload()}>{data.action}</button>
        : <Link className="btn primary" to={target}>{data.action}</Link>}
    </section>
  </main>;
}

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { failed: false };
  }

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error) {
    console.error("Unhandled render error", error);
  }

  render() {
    return this.state.failed ? <ErrorPage status={500} /> : this.props.children;
  }
}

export function GlobalErrorHandler({ children }) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const handleError = () => setFailed(true);
    const handleRejection = () => setFailed(true);
    window.addEventListener("error", handleError);
    window.addEventListener("unhandledrejection", handleRejection);
    return () => {
      window.removeEventListener("error", handleError);
      window.removeEventListener("unhandledrejection", handleRejection);
    };
  }, []);

  return failed ? <ErrorPage status={500} /> : children;
}
