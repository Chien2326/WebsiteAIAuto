# Project Context: C9Studio

## 1. Tổng quan sản phẩm
- **Loại ứng dụng:** Website tạo ảnh AI, tạo video text-to-video qua Agnes Video 2.5 Flash API, và tạo/xuất bản website một trang (one-page site) tích hợp hệ thống credit, thanh toán và trang quản trị (`/admin`).
- **Frontend:** React SPA (build bằng Vite, Node.js 22 LTS), được FastAPI phục vụ trực tiếp ở chế độ production từ `frontend/dist` (dev chạy Vite proxy `/api` tới FastAPI port `8000`).
- **Backend:** FastAPI (Python), phục vụ API auth, generation, billing, public pages và admin.

## 2. Tech Stack & Hạ tầng
- **Database:** PostgreSQL, quản lý schema qua các file SQL đánh số trong `migrations/` (`AUTO_MIGRATE=true` khi khởi động hoặc chạy `python -m app.migrate`).
- **Lưu trữ file:** Thư mục `storage/` (lưu ảnh/video tạo ra và các phiên bản website dưới `storage/sites/`), PostgreSQL chỉ lưu metadata/tham chiếu.
- **AI Provider (Pollinations):**
  - Ảnh: mặc định `tongyi-mai/z-image-turbo` (`POLLINATIONS_IMAGE_MODEL`).
  - Video: mặc định gửi prompt tới Agnes Video 2.5 Flash qua API; Agnes tạo tác vụ bất đồng bộ, backend poll đến khi hoàn tất và lưu MP4 vào thư viện. Khóa lưu ở `AGNES_API_KEY` trên backend.
  - Website: chat completions mặc định `openai/gpt-5.4-nano` (`POLLINATIONS_TEXT_MODEL`), sinh cấu trúc section có xác thực (`app/services/site_builder.py`), render static HTML/CSS không JS, xuất bản tại `/s/<slug>/` (tối đa 10 site/tài khoản).
- **Thanh toán:** VNPay, MoMo, payOS (cấu hình trong `app/core/billing.py` & `.env`), hỗ trợ mock thanh toán ở môi trường dev (`PAYMENT_MOCK_ENABLED=true`).
- **Deploy:** Hỗ trợ chạy local hoặc Docker (`docker compose up --build`), có CI tại `.github/workflows/ci.yml`.

## 3. Nghiệp vụ cốt lõi & Quy tắc bất biến
- **Credits (`app/core/credits.py`):**
  - Tài khoản mới mặc định 10 credits (ghi ledger qua trigger đăng ký).
  - Giá: Ảnh = 1 credit/ảnh (1–4 ảnh/request); Video = 2 credits/giây (5s = 10, 10s = 20); Website = 2 credits (+1 nếu kèm tạo hero photo, hoàn lại nếu ảnh lỗi).
  - Trừ credit trước khi gọi provider; lỗi/không lưu được/thiếu ảnh thì tự động hoàn credit và ghi `credit_transactions`. Phải giữ `v_credit_balance_mismatch` rỗng.
- **Xử lý job bất đồng bộ:**
  - `POST /api/{image|video|website}/generate` trả `202 Accepted` với trạng thái `queued`.
  - Job chạy nền ngay trong web process (giới hạn đồng thời mỗi process: tối đa 4 image, 2 video, 4 website; tối đa 3 job đang chạy và 1 video/user).
  - Client poll `GET /api/generations/{id}` (kèm `credits_balance` mới nhất) hoặc phân trang lịch sử qua `GET /api/generations`.
  - Background task chạy mỗi 5 phút để đánh dấu `failed` và hoàn credit cho job kẹt (`processing` > 15 phút hoặc `queued` > 30 phút).
- **Auth & Tài khoản:**
  - Hỗ trợ email/password (bắt buộc xác thực email nếu `REQUIRE_EMAIL_VERIFICATION=true`).
  - Token xác thực (48h) và reset mật khẩu (1h) dùng một lần, chỉ lưu SHA-256 hash trong `user_tokens`.
  - Đổi/reset mật khẩu hoặc đăng xuất mọi thiết bị sẽ tăng `users.session_version`.
  - Xóa tài khoản sẽ ẩn danh hóa `users`, xóa file/website đã tạo, nhưng giữ lại bảng thanh toán và sổ cái credit phục vụ kế toán.

## 4. Lưu ý vận hành hiện tại
- Rate limit đang lưu in-memory theo từng process (nếu chạy nhiều worker cần chuyển sang store chia sẻ như Redis).
- Job đang chạy trong web process nên khi scale nhiều instance/worker cần chú ý giới hạn đồng thời per-process, recovery job và IPN/webhook idempotency.