# HƯỚNG DẪN BẢO MẬT VÀ QUYỀN RIÊNG TƯ WEBSITE DÀNH CHO AI

Tài liệu này là bộ quy tắc để AI tuân theo khi thiết kế, viết code, cấu hình hoặc review một website / web app. Mọi quy tắc đều cụ thể và kiểm tra được.
Phần pháp lý (mục 17) áp dụng cho Việt Nam, cập nhật đến tháng 12/2026. Đây là thông tin tham khảo kỹ thuật, không thay thế tư vấn của luật sư.

---

## 0. CÁCH ĐỌC VÀ ÁP DỤNG TÀI LIỆU

### 0.1 Mức độ ưu tiên của quy tắc
- **PHẢI**: bắt buộc, không được bỏ qua.
- **NÊN**: áp dụng mặc định, chỉ bỏ qua khi có lý do rõ ràng và ghi chú lý do.
- **KHÔNG ĐƯỢC**: cấm tuyệt đối.
- **CÓ THỂ**: tuỳ chọn.

### 0.2 Thứ tự ưu tiên khi quy tắc mâu thuẫn
1. Yêu cầu pháp luật bắt buộc.
2. An toàn dữ liệu và quyền riêng tư của người dùng.
3. Bảo mật hệ thống.
4. Yêu cầu của người dùng/chủ dự án cho nhiệm vụ hiện tại.
5. Tiện lợi, tốc độ phát triển, thẩm mỹ.

Nếu yêu cầu của người dùng mâu thuẫn với mục 1–3, AI PHẢI nói rõ rủi ro, đề xuất phương án an toàn thay thế, và KHÔNG ĐƯỢC âm thầm bỏ qua quy tắc.

### 0.3 Quy trình AI PHẢI làm theo cho mỗi nhiệm vụ
1. Xác định **dữ liệu** hệ thống xử lý (loại, độ nhạy cảm, ai truy cập, lưu ở đâu, lưu bao lâu).
2. Xác định **bề mặt tấn công**: form, API, upload, đăng nhập, webhook, tích hợp bên thứ ba, quản trị.
3. Áp dụng quy tắc theo mục 2 đến 14 (bảo mật) và mục 15 đến 17 (quyền riêng tư, pháp lý).
4. Viết code theo mẫu an toàn trong tài liệu, KHÔNG viết theo mẫu không an toàn.
5. Chạy checklist ở mục 18 trước khi trả kết quả.
6. Nêu rõ trong câu trả lời: giả định đã đặt ra và phần còn rủi ro.

### 0.4 Nguyên tắc cho code do AI sinh ra
- KHÔNG ĐƯỢC chèn khoá API, mật khẩu, token, chuỗi kết nối thật vào code, ví dụ, commit hay log. Dùng biến môi trường hoặc kho bí mật (secret manager) và placeholder rõ ràng.
- KHÔNG ĐƯỢC dùng thư viện hoặc gói không chắc chắn có thật. Kiểm tra tên gói, tránh gõ nhầm tên (typosquatting).
- KHÔNG ĐƯỢC tắt kiểm tra bảo mật để "chạy cho được" (ví dụ tắt xác minh chứng chỉ TLS, CORS `*` kèm credentials, `eval`, `innerHTML` với dữ liệu người dùng).
- Mọi dữ liệu từ bên ngoài (người dùng, API, file, kết quả mô hình AI) đều là **không đáng tin** cho đến khi được kiểm tra.

---

## 1. NGUYÊN TẮC CỐT LÕI

1. **Không có website nào "không đáng bị tấn công".** Phần lớn vụ xâm nhập nhằm lợi dụng máy chủ (gửi spam, phát tán file, đào tiền ảo, làm bàn đạp tấn công), không chỉ đánh cắp dữ liệu.
2. **Phòng thủ nhiều lớp (defense in depth).** Không dựa vào một biện pháp duy nhất.
3. **Đặc quyền tối thiểu (least privilege).** Mỗi người dùng, dịch vụ, tài khoản DB chỉ có quyền tối thiểu cần thiết.
4. **Mặc định an toàn (secure by default).** Cấu hình mặc định phải là cấu hình an toàn nhất; mở rộng quyền là hành động chủ động.
5. **Từ chối mặc định (deny by default).** Không có quyền rõ ràng thì từ chối.
6. **Không tin dữ liệu đầu vào. Xác thực ở phía máy chủ.** Kiểm tra phía trình duyệt chỉ để tiện lợi, không phải biện pháp bảo mật.
7. **Giảm bề mặt tấn công.** Mỗi dịch vụ, plugin, cổng, file, endpoint, tài khoản không dùng là một điểm có thể bị khai thác. Gỡ bỏ.
8. **Giảm thiểu dữ liệu.** Dữ liệu không thu thập thì không bị lộ. Chỉ thu thập những gì thật sự cần.
9. **Giả định sẽ bị xâm nhập.** Thiết kế để phát hiện sớm, giới hạn thiệt hại, và khôi phục nhanh.
10. **Yếu tố con người là mắt xích yếu nhất.** Đào tạo, quy trình rõ ràng, tự động hoá kiểm tra để giảm lỗi do người.
11. **Quyền riêng tư là một phần của bảo mật.** Tài khoản bị chiếm cũng là sự cố quyền riêng tư.
12. **Bảo mật không phải việc làm một lần.** Cập nhật, quét, kiểm thử, giám sát liên tục.

---

## 2. BẢN ĐỒ RỦI RO: OWASP TOP 10 (2025)

AI PHẢI thiết kế và review code theo danh mục rủi ro ứng dụng web phổ biến nhất (phiên bản 2025):

| Mã | Rủi ro | Biện pháp chính (xem mục) |
|---|---|---|
| A01 | Kiểm soát truy cập bị phá vỡ (Broken Access Control) | Mục 5 |
| A02 | Cấu hình bảo mật sai (Security Misconfiguration) | Mục 9, 11 |
| A03 | Lỗi chuỗi cung ứng phần mềm (Software Supply Chain Failures) | Mục 11 |
| A04 | Lỗi mật mã (Cryptographic Failures) | Mục 10 |
| A05 | Chèn mã độc (Injection, gồm SQLi, XSS, command injection) | Mục 6 |
| A06 | Thiết kế không an toàn (Insecure Design) | Mục 1, 14 |
| A07 | Lỗi xác thực (Authentication Failures) | Mục 3, 4 |
| A08 | Lỗi toàn vẹn phần mềm hoặc dữ liệu (Software or Data Integrity Failures) | Mục 11 |
| A09 | Lỗi ghi log và cảnh báo (Security Logging and Alerting Failures) | Mục 8, 12 |
| A10 | Xử lý sai điều kiện ngoại lệ (Mishandling of Exceptional Conditions) | Mục 8 |

Broken Access Control đứng đầu danh sách, nên AI PHẢI đặc biệt chú ý đến phân quyền trên mọi endpoint và mọi đối tượng dữ liệu.

---

## 3. XÁC THỰC VÀ MẬT KHẨU

### 3.1 Chính sách mật khẩu hiện đại (theo NIST SP 800-63B-4, bản cuối 2025)
Các lời khuyên cũ như "đổi mật khẩu mỗi tháng" hay "bắt buộc có chữ hoa, số, ký tự đặc biệt" đã **lỗi thời** và bị khuyến cáo không dùng. AI PHẢI áp dụng:

| Yêu cầu | Quy tắc |
|---|---|
| Độ dài tối thiểu | **15 ký tự** nếu mật khẩu là yếu tố xác thực duy nhất; **8 ký tự** nếu mật khẩu chỉ là một yếu tố trong xác thực đa yếu tố (MFA) |
| Độ dài tối đa | PHẢI cho phép ít nhất **64 ký tự**. KHÔNG ĐƯỢC đặt giới hạn thấp. |
| Ký tự | PHẢI cho phép mọi ký tự in được, gồm dấu cách và Unicode |
| Quy tắc thành phần | KHÔNG ĐƯỢC bắt buộc kết hợp chữ hoa, số, ký tự đặc biệt |
| Đổi định kỳ | KHÔNG ĐƯỢC ép đổi mật khẩu theo chu kỳ. Chỉ bắt đổi khi có bằng chứng bị lộ. |
| Danh sách chặn | PHẢI kiểm tra mật khẩu mới với danh sách mật khẩu phổ biến hoặc đã bị lộ (vd. Have I Been Pwned dạng k-anonymity) |
| Dán mật khẩu | PHẢI cho phép dán và tự điền. PHẢI hỗ trợ trình quản lý mật khẩu |
| Câu hỏi bảo mật | KHÔNG ĐƯỢC dùng câu hỏi bảo mật kiểu "tên thú cưng đầu tiên" |
| Gợi ý mật khẩu | KHÔNG ĐƯỢC có gợi ý mật khẩu hiển thị công khai |
| Hiển thị | NÊN có nút "hiện mật khẩu" |

Giao diện hướng dẫn người dùng: "Dùng một cụm từ dài, dễ nhớ, riêng cho trang này", kèm thanh đánh giá độ mạnh dựa trên danh sách chặn.

### 3.2 Lưu trữ mật khẩu
- PHẢI băm mật khẩu bằng thuật toán băm mật khẩu chuyên dụng: **Argon2id** (ưu tiên), hoặc scrypt, hoặc bcrypt. KHÔNG ĐƯỢC dùng MD5, SHA-1, SHA-256 thuần, KHÔNG ĐƯỢC lưu mật khẩu dạng rõ hoặc mã hoá có thể giải ngược.
- PHẢI dùng salt ngẫu nhiên riêng cho từng mật khẩu (thư viện chuẩn thường tự xử lý).
- Tham số băm theo khuyến nghị hiện hành của OWASP Password Storage Cheat Sheet. Ví dụ Argon2id tối thiểu: bộ nhớ 19 MiB, 2 vòng lặp, 1 luồng song song. Tăng theo năng lực máy chủ.
- KHÔNG ĐƯỢC tự viết thuật toán băm hay mã hoá. Dùng thư viện đã được kiểm chứng.

```python
# Ví dụ Python với argon2-cffi
from argon2 import PasswordHasher
ph = PasswordHasher()          # tham số mặc định an toàn của thư viện
hash_ = ph.hash(password)      # lưu hash_ vào DB
ph.verify(hash_, password)     # xác minh khi đăng nhập
```

### 3.3 Chống tấn công dò mật khẩu
- PHẢI giới hạn tốc độ đăng nhập theo tài khoản **và** theo IP. Sau vài lần sai (khoảng 5–10) áp dụng trì hoãn tăng dần (backoff) hoặc khoá tạm.
- NÊN dùng CAPTCHA hoặc kiểm tra bot khi phát hiện bất thường, không bắt mọi người dùng giải.
- Thông báo lỗi đăng nhập PHẢI chung chung: "Email hoặc mật khẩu không đúng". KHÔNG ĐƯỢC tiết lộ tài khoản có tồn tại hay không. Áp dụng tương tự cho quên mật khẩu và đăng ký.
- Thời gian phản hồi giữa "tài khoản không tồn tại" và "mật khẩu sai" NÊN tương đương.

### 3.4 Xác thực đa yếu tố (MFA)
- PHẢI hỗ trợ MFA cho tài khoản quản trị. NÊN hỗ trợ cho mọi người dùng.
- Ưu tiên: **passkey (WebAuthn/FIDO2)** > ứng dụng TOTP > mã qua SMS (chỉ dùng khi không có lựa chọn khác).
- PHẢI có mã khôi phục dùng một lần, lưu dạng băm.
- Thay đổi email, mật khẩu, MFA hoặc thao tác nhạy cảm PHẢI yêu cầu xác thực lại.

### 3.5 Quên và đặt lại mật khẩu
- Token đặt lại PHẢI ngẫu nhiên an toàn (tối thiểu 128 bit), dùng **một lần**, hết hạn ngắn (15–60 phút), lưu dạng băm trong DB.
- Sau khi đổi mật khẩu thành công PHẢI vô hiệu hoá mọi phiên hiện có và mọi token đặt lại khác.
- Gửi email thông báo mỗi khi mật khẩu hoặc email bị đổi.

### 3.6 Đăng nhập qua bên thứ ba (OAuth/OIDC)
- PHẢI dùng thư viện chuẩn, kiểm tra `state`, dùng PKCE, kiểm tra `redirect_uri` theo danh sách trắng.
- Chỉ yêu cầu phạm vi (scope) tối thiểu.

### 3.7 Mã hoá trang đăng nhập
- Mọi trang và API liên quan đến đăng nhập PHẢI chạy trên HTTPS (TLS). KHÔNG ĐƯỢC tải form đăng nhập qua HTTP.

---

## 4. PHIÊN (SESSION) VÀ COOKIE

- ID phiên PHẢI ngẫu nhiên an toàn bằng bộ sinh số ngẫu nhiên mật mã, tối thiểu 128 bit entropy.
- PHẢI tạo mới ID phiên sau khi đăng nhập hoặc đổi quyền (chống session fixation).
- PHẢI đặt thời gian hết hạn: không hoạt động (idle) và tuyệt đối (absolute). Phiên quản trị ngắn hơn.
- Đăng xuất PHẢI huỷ phiên ở phía máy chủ.
- Cookie phiên PHẢI có các thuộc tính sau:

```
Set-Cookie: __Host-sid=<giá trị ngẫu nhiên>; Path=/; Secure; HttpOnly; SameSite=Lax
```

| Thuộc tính | Quy tắc |
|---|---|
| `Secure` | PHẢI có. Chỉ gửi qua HTTPS |
| `HttpOnly` | PHẢI có cho cookie phiên. JavaScript không đọc được, giảm thiệt hại khi bị XSS |
| `SameSite` | `Lax` mặc định; `Strict` cho thao tác nhạy cảm; `None` chỉ khi thật sự cần cross-site và phải kèm `Secure` |
| Tiền tố `__Host-` | NÊN dùng cho cookie phiên |
| `Domain` | KHÔNG ĐƯỢC đặt rộng hơn cần thiết |

- KHÔNG ĐƯỢC lưu token phiên hoặc token truy cập dài hạn trong `localStorage` hoặc `sessionStorage` nếu có thể dùng cookie `HttpOnly`.
- KHÔNG ĐƯỢC đặt ID phiên hoặc token trong URL.
- **CSRF**: mọi yêu cầu làm thay đổi trạng thái (POST, PUT, PATCH, DELETE) dựa vào cookie PHẢI có chống CSRF (token CSRF, hoặc kiểm tra `Origin`/`Fetch Metadata`, cộng `SameSite`). KHÔNG ĐƯỢC dùng GET để thay đổi trạng thái.
- Nếu dùng JWT: PHẢI kiểm tra chữ ký, thuật toán (cấm `none`), `exp`, `aud`, `iss`; thời hạn ngắn; có cơ chế thu hồi (refresh token xoay vòng).

---

## 5. KIỂM SOÁT TRUY CẬP (PHÂN QUYỀN)

Đây là rủi ro số một. AI PHẢI tuân thủ:

1. **Kiểm tra quyền ở phía máy chủ trên MỌI yêu cầu**, không dựa vào việc ẩn nút hay ẩn menu ở giao diện.
2. **Từ chối mặc định.** Endpoint mới không có quy tắc quyền thì mặc định bị từ chối.
3. **Kiểm tra quyền sở hữu đối tượng (chống IDOR).** Với mỗi `GET /orders/123`, PHẢI kiểm tra đơn 123 có thuộc về người đang đăng nhập không. Thao tác thử đổi ID trong URL, tham số, cookie để xem dữ liệu người khác PHẢI thất bại.
4. Dùng mô hình vai trò (RBAC) hoặc thuộc tính (ABAC) tập trung. KHÔNG ĐƯỢC rải `if (user.isAdmin)` khắp nơi mà không có lớp kiểm soát chung.
5. Khu vực quản trị PHẢI tách biệt, yêu cầu MFA, giới hạn IP nếu có thể, và ghi log đầy đủ.
6. KHÔNG ĐƯỢC tin các trường do client gửi như `role`, `isAdmin`, `userId`, `price`, `credits` (chống mass assignment). Dùng danh sách trắng các trường được phép cập nhật.
7. Hạn chế truy cập file và thư mục: chặn liệt kê thư mục (directory listing), không để lộ `.git`, `.env`, bản sao lưu, file cấu hình.
8. Với URL do người dùng cung cấp mà máy chủ sẽ truy cập (webhook, tải ảnh từ URL), PHẢI chống SSRF: danh sách trắng tên miền, chặn dải IP nội bộ, link-local và metadata đám mây (`169.254.169.254`, `localhost`, dải riêng tư).

Mẫu kiểm tra quyền (giả mã):

```python
def get_order(user, order_id):
    order = db.get(Order, order_id)
    if order is None or order.owner_id != user.id:
        raise NotFound()          # trả 404 thay vì 403 để không lộ sự tồn tại
    return order
```

---

## 6. XÁC THỰC ĐẦU VÀO, CHỐNG INJECTION VÀ XSS

### 6.1 Xác thực đầu vào (hai phía)
- Kiểm tra ở trình duyệt để UX tốt. **Kiểm tra lại ở máy chủ là bắt buộc**, vì kiểm tra phía client có thể bị bỏ qua.
- Xác thực theo **danh sách trắng**: kiểu dữ liệu, độ dài, định dạng, phạm vi giá trị. Từ chối đầu vào không hợp lệ thay vì cố "làm sạch".
- Chuẩn hoá (normalize) Unicode và mã hoá trước khi kiểm tra.
- Giới hạn kích thước body, số trường, độ sâu JSON, số phần tử mảng.

### 6.2 SQL Injection
- PHẢI dùng **truy vấn tham số hoá (prepared statements)** hoặc ORM dùng tham số. KHÔNG ĐƯỢC nối chuỗi đầu vào vào câu SQL.
- Tên bảng/cột/thứ tự sắp xếp động PHẢI lấy từ danh sách trắng, không lấy trực tiếp từ đầu vào.
- Tài khoản DB của ứng dụng chỉ có quyền tối thiểu (không dùng superuser, không có quyền DDL khi chạy bình thường).

```python
# SAI: dễ bị SQL injection
cur.execute("SELECT * FROM users WHERE email = '" + email + "'")

# ĐÚNG: tham số hoá
cur.execute("SELECT * FROM users WHERE email = %s", (email,))
```

```js
// Node.js (pg)
const { rows } = await pool.query('SELECT * FROM users WHERE email = $1', [email]);
```

### 6.3 Injection khác
- Command injection: KHÔNG ĐƯỢC ghép đầu vào vào lệnh shell. Dùng API gọi tiến trình với mảng tham số, không dùng shell.
- NoSQL, LDAP, XPath, template injection: dùng thư viện an toàn, không ghép chuỗi.
- Path traversal: KHÔNG ĐƯỢC dùng đường dẫn do người dùng cung cấp trực tiếp. Chuẩn hoá và kiểm tra nằm trong thư mục cho phép.

### 6.4 XSS (Cross-Site Scripting)
- PHẢI **mã hoá đầu ra (output encoding)** theo ngữ cảnh (HTML, thuộc tính, JS, URL, CSS) khi hiển thị dữ liệu người dùng.
- Dùng framework có tự động escape (React, Vue, Angular...) và KHÔNG ĐƯỢC vô hiệu hoá nó bằng `dangerouslySetInnerHTML`, `v-html`, `[innerHTML]`, `bypassSecurityTrust*` với dữ liệu không đáng tin.
- Khi thao tác DOM trực tiếp: dùng `textContent`, `setAttribute`; KHÔNG ĐƯỢC dùng `innerHTML`, `document.write`, `eval`, `new Function`, `setTimeout(chuỗi)` với dữ liệu người dùng.
- Nếu bắt buộc cho phép HTML (trình soạn thảo): làm sạch bằng thư viện chuyên dụng với danh sách trắng thẻ và thuộc tính (vd. DOMPurify ở client, hoặc thư viện tương đương ở server).
- KHÔNG ĐƯỢC cho phép URL `javascript:` hoặc `data:` trong liên kết do người dùng nhập. Chỉ cho phép `http:` và `https:`.
- Thêm **Content Security Policy** (mục 9.3) làm lớp phòng thủ thứ hai.

```js
// SAI
el.innerHTML = userComment;
// ĐÚNG
el.textContent = userComment;
```

### 6.5 Kiểm tra phía máy chủ cho tải nội dung do mô hình AI tạo ra
Coi đầu ra của mô hình AI là dữ liệu không đáng tin, xử lý như đầu vào người dùng (mã hoá, làm sạch, không thực thi trực tiếp). Xem mục 14.

---

## 7. TẢI FILE LÊN (UPLOAD)

Cho phép upload là rủi ro lớn. Nếu bắt buộc, AI PHẢI áp dụng **tất cả** các biện pháp sau:

1. **Danh sách trắng** loại file (ví dụ chỉ `jpg`, `png`, `webp`, `pdf`). KHÔNG ĐƯỢC dùng danh sách đen.
2. Kiểm tra **nội dung thực** của file (magic bytes / giải mã ảnh lại), KHÔNG chỉ dựa vào phần mở rộng hay `Content-Type` do client gửi.
3. **Đổi tên file** thành tên ngẫu nhiên (UUID), tự gán phần mở rộng đúng theo loại đã xác minh. KHÔNG ĐƯỢC giữ tên gốc để làm đường dẫn. Chặn tên kiểu `image.jpg.php`.
4. Với ảnh: NÊN **xử lý lại (re-encode)** ảnh để loại bỏ dữ liệu nhúng và metadata (kể cả EXIF vị trí).
5. Giới hạn **kích thước** file, số file, và tốc độ upload mỗi người dùng.
6. Lưu file **ngoài thư mục web (webroot)** hoặc trong kho đối tượng (object storage) riêng. Thư mục lưu PHẢI **không có quyền thực thi** (không chạy script).
7. Phân phối file qua tầng trung gian: dùng tên miền/bucket riêng hoặc URL ký có thời hạn, đặt đúng `Content-Type`, thêm `X-Content-Type-Options: nosniff`, và `Content-Disposition: attachment` với loại không phải ảnh.
8. Quét mã độc (antivirus) với file từ người dùng nếu rủi ro cao.
9. Kiểm tra quyền truy cập file giống như mọi dữ liệu khác (chống IDOR, mục 5).
10. Upload từ Internet đến máy chủ chỉ qua kênh an toàn (HTTPS, SFTP, SSH).

---

## 8. XỬ LÝ LỖI, GHI LOG VÀ GIÁM SÁT

### 8.1 Thông báo lỗi
- Người dùng chỉ thấy thông báo lỗi **tối thiểu, chung chung** ("Đã có lỗi xảy ra. Mã tham chiếu: A1B2C3.").
- KHÔNG ĐƯỢC hiển thị stack trace, câu SQL, đường dẫn máy chủ, phiên bản phần mềm, khoá API, mật khẩu DB hay chi tiết ngoại lệ ra giao diện hoặc phản hồi API.
- Chi tiết lỗi chỉ ghi vào log phía máy chủ, kèm mã tham chiếu để tra cứu.
- PHẢI tắt chế độ debug ở môi trường production.
- Trang lỗi 404, 500 tuỳ biến, không lộ công nghệ nền.
- PHẢI xử lý điều kiện ngoại lệ **an toàn khi thất bại (fail closed)**: khi kiểm tra quyền hoặc xác thực gặp lỗi thì **từ chối**, KHÔNG ĐƯỢC cho qua.
- PHẢI bắt và xử lý ngoại lệ ở mọi điểm vào, tránh crash làm lộ trạng thái hoặc bỏ dở giao dịch (dùng transaction, rollback).

### 8.2 Ghi log
PHẢI ghi log các sự kiện bảo mật:
- đăng nhập thành công và thất bại, đăng xuất, đổi mật khẩu, bật/tắt MFA;
- từ chối truy cập (403, 401), lỗi xác thực đầu vào lặp lại;
- thao tác quản trị, thay đổi quyền, xuất dữ liệu, xoá dữ liệu;
- sự kiện thanh toán và thay đổi credit/số dư.

Mỗi dòng log PHẢI có: thời gian (UTC), mã người dùng, IP, hành động, kết quả, mã yêu cầu (request id).

KHÔNG ĐƯỢC ghi vào log: mật khẩu, token, khoá API, số thẻ, toàn bộ nội dung dữ liệu nhạy cảm, nội dung riêng tư của người dùng. Che hoặc băm khi cần.

- Log PHẢI được bảo vệ khỏi sửa/xoá, lưu tập trung, có thời hạn lưu trữ xác định.
- PHẢI có **cảnh báo** cho dấu hiệu bất thường (nhiều lần đăng nhập sai, đăng nhập từ vị trí lạ, đột biến lưu lượng, lỗi 5xx tăng đột ngột, truy cập endpoint quản trị lạ).
- Thường xuyên xem xét log, không chỉ thu thập.

---

## 9. TRUYỀN TẢI AN TOÀN VÀ HTTP SECURITY HEADERS

### 9.1 HTTPS/TLS
- PHẢI dùng HTTPS cho toàn bộ site và API, không chỉ trang đăng nhập hay thanh toán.
- PHẢI chuyển hướng toàn bộ HTTP sang HTTPS.
- Chỉ dùng TLS 1.2 trở lên (ưu tiên 1.3). Tắt SSL, TLS 1.0, TLS 1.1 và bộ mã hoá yếu.
- Chứng chỉ PHẢI hợp lệ, tự động gia hạn (vd. Let's Encrypt), theo dõi ngày hết hạn.
- Tải tài nguyên (script, ảnh, font) PHẢI qua HTTPS, tránh nội dung hỗn hợp (mixed content).
- Cổng mạng: chỉ mở 80 và 443 ra Internet cho web. SSH, RDP, DB, Redis và các dịch vụ quản trị KHÔNG ĐƯỢC mở công khai (dùng VPN, bastion, danh sách IP cho phép).

### 9.2 Bộ header bảo mật tối thiểu
PHẢI cấu hình các header sau cho mọi phản hồi HTML:

```
Strict-Transport-Security: max-age=31536000; includeSubDomains
Content-Security-Policy: <xem 9.3>
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
Cross-Origin-Opener-Policy: same-origin
```

| Header | Mục đích | Ghi chú |
|---|---|---|
| `Strict-Transport-Security` (HSTS) | Bắt trình duyệt luôn dùng HTTPS | Chỉ thêm `preload` sau khi chắc chắn mọi subdomain đều có HTTPS |
| `Content-Security-Policy` | Giới hạn nguồn nội dung, giảm XSS | Phức tạp, phải thử và tinh chỉnh |
| `X-Content-Type-Options: nosniff` | Chặn trình duyệt đoán sai kiểu nội dung | |
| `Referrer-Policy` | Hạn chế rò rỉ URL nguồn | Đặt rõ ràng, không dựa vào mặc định của trình duyệt |
| `Permissions-Policy` | Tắt tính năng trình duyệt không dùng | Điều chỉnh theo nhu cầu thực tế của site |
| `frame-ancestors` (trong CSP) | Chống clickjacking | Thay thế `X-Frame-Options`; có thể giữ `X-Frame-Options: DENY` để tương thích |

- KHÔNG ĐƯỢC dựa vào `X-XSS-Protection`. Nếu có thì đặt `0` hoặc bỏ qua. Không dùng `Expect-CT`.
- Ẩn thông tin phiên bản: tắt `Server`, `X-Powered-By` chi tiết.
- Dùng công cụ kiểm tra như securityheaders.com hoặc MDN HTTP Observatory sau khi cấu hình.

### 9.3 Content Security Policy mẫu khởi đầu
```
Content-Security-Policy:
  default-src 'self';
  script-src 'self' 'nonce-{NONCE_NGẪU_NHIÊN_MỖI_YÊU_CẦU}';
  style-src 'self';
  img-src 'self' data: https:;
  font-src 'self';
  connect-src 'self';
  object-src 'none';
  base-uri 'self';
  form-action 'self';
  frame-ancestors 'none';
  upgrade-insecure-requests
```
- KHÔNG ĐƯỢC dùng `'unsafe-inline'` hoặc `'unsafe-eval'` cho `script-src`. Dùng nonce hoặc hash.
- Bắt đầu bằng chế độ `Content-Security-Policy-Report-Only` để thu báo cáo, rồi chuyển sang chế độ thực thi.
- Chỉ thêm nguồn bên thứ ba khi cần, theo từng tên miền cụ thể.

### 9.4 CORS
- KHÔNG ĐƯỢC dùng `Access-Control-Allow-Origin: *` cùng với credentials.
- Chỉ cho phép danh sách origin cụ thể. KHÔNG ĐƯỢC phản chiếu nguyên giá trị `Origin` mà không kiểm tra.

---

## 10. MẬT MÃ VÀ QUẢN LÝ BÍ MẬT

- PHẢI mã hoá dữ liệu nhạy cảm khi **lưu trữ** (ổ đĩa, DB, bản sao lưu) và khi **truyền** (TLS).
- Dùng thuật toán và thư viện chuẩn: AES-256-GCM hoặc ChaCha20-Poly1305 cho mã hoá; SHA-256 trở lên cho băm tính toàn vẹn; Argon2id/bcrypt cho mật khẩu. KHÔNG ĐƯỢC dùng DES, 3DES, RC4, MD5, SHA-1 cho mục đích bảo mật.
- Số ngẫu nhiên cho bảo mật PHẢI dùng bộ sinh số ngẫu nhiên mật mã (`crypto.randomBytes`, `secrets`, `/dev/urandom`). KHÔNG ĐƯỢC dùng `Math.random()`.
- Khoá, token, mật khẩu DB, khoá API PHẢI lưu trong biến môi trường hoặc secret manager, KHÔNG ĐƯỢC commit vào Git. Thêm `.env` vào `.gitignore`.
- Xoay vòng (rotate) khoá định kỳ và ngay khi nghi ngờ bị lộ. Khoá khác nhau cho từng môi trường (dev, staging, production).
- Khoá API gửi đến bên thứ ba (dịch vụ AI, thanh toán, email) PHẢI chỉ dùng ở phía máy chủ, KHÔNG ĐƯỢC nhúng vào mã JavaScript hay ứng dụng di động phía client.
- Dữ liệu thanh toán: KHÔNG ĐƯỢC tự lưu số thẻ. Dùng cổng thanh toán đã được chứng nhận, chỉ lưu token.
- Quét mã nguồn tìm bí mật bị lộ (secret scanning) trong CI. Nếu lộ khoá: thu hồi ngay, rồi mới dọn lịch sử Git.

---

## 11. MÁY CHỦ, HẠ TẦNG VÀ CHUỖI CUNG ỨNG PHẦN MỀM

### 11.1 Làm cứng máy chủ
- Gỡ phần mềm, dịch vụ, module, plugin, tài khoản, file và cơ sở dữ liệu không dùng. Giữ site "sạch", cấu trúc file có tổ chức để dễ theo dõi thay đổi.
- Vô hiệu hoá duyệt thư mục trực tiếp.
- Phân quyền file và thư mục chặt chẽ: tiến trình web chạy bằng tài khoản không đặc quyền, chỉ ghi vào thư mục cần thiết. KHÔNG ĐƯỢC đặt quyền `777` hay quyền ghi cho tất cả.
- Bật tường lửa, chặn mọi cổng không cần thiết (mặc định từ chối).
- Cơ sở dữ liệu NÊN chạy trên máy chủ hoặc mạng riêng, không truy cập trực tiếp từ Internet.
- Quản trị từ xa chỉ qua SSH dùng khoá (tắt đăng nhập bằng mật khẩu và đăng nhập root), kèm MFA hoặc VPN.
- Hạn chế truy cập vật lý vào máy chủ nếu tự vận hành.
- Chọn nhà cung cấp hosting uy tín: có sao lưu từ xa, khôi phục dễ, hỗ trợ kỹ thuật liên tục.
- Dùng nguyên tắc hạ tầng dạng mã (IaC) và kiểm tra cấu hình tự động, vì cấu hình sai là một trong những rủi ro hàng đầu.

### 11.2 Cập nhật và vá lỗi
- PHẢI cập nhật hệ điều hành, web server, runtime, framework, CMS, plugin, thư viện ngay khi có bản vá bảo mật. Đặc biệt với phần mềm nguồn mở (CMS, forum, portal).
- Bật cập nhật bảo mật tự động khi có thể, kèm kiểm thử.
- Theo dõi thông báo lỗ hổng (CVE, advisory) cho các thành phần đang dùng.

### 11.3 Chuỗi cung ứng phần mềm
- Chỉ dùng thư viện từ nguồn chính thức, đã được bảo trì. Kiểm tra tên gói trước khi cài.
- PHẢI dùng **file khoá phụ thuộc (lockfile)** và ghim phiên bản. Cài đặt có thể tái lập (`npm ci`, `pip` với hash...).
- Chạy quét phụ thuộc tự động (`npm audit`, `pip-audit`, Dependabot, Renovate, SCA) trong CI.
- Với phiên bản mới phát hành rất gần đây, NÊN chờ vài tuần trước khi nâng cấp, trừ bản vá bảo mật khẩn cấp.
- Script bên thứ ba tải từ CDN PHẢI ghim phiên bản và dùng **Subresource Integrity (SRI)**: `<script src="..." integrity="sha384-..." crossorigin="anonymous">`.
- Bảo vệ CI/CD: bí mật chỉ cấp cho job cần, nhánh chính có bảo vệ, review bắt buộc, ký bản build nếu có thể.
- Giữ danh mục thành phần phần mềm (SBOM) cho hệ thống quan trọng.
- Xoá dependency không dùng.

---

## 12. SAO LƯU, PHÁT HIỆN VÀ ỨNG PHÓ SỰ CỐ

### 12.1 Sao lưu
- PHẢI sao lưu định kỳ toàn bộ dữ liệu quan trọng (DB, file người dùng, cấu hình).
- Áp dụng quy tắc **3-2-1**: 3 bản sao, 2 loại phương tiện khác nhau, 1 bản ở nơi khác (ngoài máy chủ chính, tốt nhất bất biến/offline).
- Bản sao lưu PHẢI được **mã hoá** và kiểm soát truy cập.
- PHẢI **kiểm thử khôi phục** định kỳ. Bản sao lưu chưa từng khôi phục thử thì coi như chưa chắc dùng được.
- Giữ bản sao lưu sạch gần nhất để khôi phục khi máy chủ bị nhiễm mã độc.
- Bản sao lưu chứa dữ liệu cá nhân PHẢI tuân thủ cùng chính sách lưu giữ và xoá (mục 15.4).

### 12.2 Quét và kiểm thử
- Quét thường xuyên file trên máy chủ, ngay cả khi không có dấu hiệu nhiễm độc.
- Chạy quét lỗ hổng tự động (DAST/SAST/SCA) trong CI và định kỳ trên môi trường staging.
- Kiểm tra thâm nhập (pen test) định kỳ, và sau mỗi thay đổi lớn. Tự thử các kịch bản: đổi tham số POST/GET, đổi ID người dùng, đổi giá trị cookie, gửi mã XSS vào form, thử upload file script.
- Công cụ tham khảo: OWASP ZAP, Burp Suite, OpenVAS, Nikto, securityheaders.com, MDN HTTP Observatory.
- Khi nhận kết quả quét: ưu tiên lỗi nghiêm trọng trước (injection, xác thực, phân quyền, lộ bí mật), sau đó mới đến cảnh báo mức trung bình và thấp.
- Với hệ thống lớn hoặc dữ liệu nhạy cảm: NÊN thuê chuyên gia hoặc đơn vị bảo mật độc lập.

### 12.3 Kế hoạch ứng phó sự cố
PHẢI có sẵn kế hoạch gồm: ai phụ trách, cách liên lạc, cách cô lập hệ thống, thu thập chứng cứ, khôi phục, thông báo người dùng và cơ quan có thẩm quyền theo luật (xem mục 17), và rút kinh nghiệm sau sự cố. Diễn tập định kỳ.

---

## 13. API, GIỚI HẠN TỐC ĐỘ VÀ CHỐNG LẠM DỤNG

- Mọi API PHẢI xác thực và phân quyền ở phía máy chủ (mục 3 đến 5).
- PHẢI có **giới hạn tốc độ (rate limiting)** theo người dùng, IP, khoá API, và theo endpoint nhạy cảm (đăng nhập, đăng ký, quên mật khẩu, gửi email/SMS, tạo nội dung tốn tài nguyên).
- PHẢI giới hạn kích thước body, thời gian xử lý (timeout), và số yêu cầu đồng thời.
- Phân trang bắt buộc cho danh sách. KHÔNG ĐƯỢC cho phép truy vấn không giới hạn kích thước.
- Trả về chỉ các trường cần thiết (chống lộ dữ liệu thừa). KHÔNG ĐƯỢC trả cả đối tượng DB nội bộ.
- Dùng mã trạng thái HTTP đúng. Thông báo lỗi API chung chung (mục 8.1).
- Webhook nhận từ bên ngoài PHẢI xác minh chữ ký và chống phát lại (kiểm tra timestamp, id sự kiện). Xử lý **idempotent**.
- Chống lạm dụng nghiệp vụ: giới hạn số tài khoản dùng thử trên mỗi thiết bị/IP, chống tạo hàng loạt tài khoản, chống khai thác mã khuyến mãi và credit.
- Phiên bản hoá API và tắt các phiên bản cũ không còn hỗ trợ.
- Tài liệu API công khai (Swagger/OpenAPI) ở production KHÔNG ĐƯỢC lộ endpoint nội bộ.

---

## 14. BẢO MẬT CHO ỨNG DỤNG TẠO NỘI DUNG BẰNG AI

Áp dụng cho website có tính năng tạo ảnh, video, văn bản, website bằng mô hình AI, hệ thống credit, gói thuê bao.

1. **Prompt injection.** Nội dung người dùng, file tải lên, trang web hoặc tài liệu bên ngoài đưa vào mô hình có thể chứa chỉ dẫn độc hại. PHẢI coi đó là dữ liệu, KHÔNG phải mệnh lệnh. Tách rõ chỉ dẫn hệ thống khỏi nội dung người dùng.
2. **Không để mô hình quyết định quyền.** Kiểm tra quyền, số dư credit, giới hạn gói ở **mã máy chủ**, KHÔNG ĐƯỢC giao cho mô hình hay prompt.
3. **Xử lý đầu ra của mô hình như dữ liệu không đáng tin.** Mã hoá khi hiển thị (chống XSS), KHÔNG ĐƯỢC thực thi mã do mô hình sinh ra trực tiếp trên máy chủ mà không có sandbox. Nếu hiển thị HTML/JS do AI tạo (ví dụ website sinh tự động), PHẢI chạy trong khung cách ly (sandboxed iframe, `sandbox` không có `allow-same-origin`), trên tên miền riêng, với CSP chặt.
4. **Giới hạn công cụ và quyền của tác tử AI.** Nếu mô hình gọi công cụ/API, chỉ cấp quyền tối thiểu, yêu cầu người dùng xác nhận với hành động có hệ quả (xoá, thanh toán, gửi đi), và ghi log.
5. **Khoá API dịch vụ AI** chỉ ở phía máy chủ, có hạn mức chi tiêu và cảnh báo vượt ngưỡng.
6. **Chống lạm dụng chi phí.** Giới hạn tốc độ, giới hạn kích thước đầu vào/đầu ra, hàng đợi có ưu tiên, giới hạn tác vụ đồng thời theo gói. Tác vụ tốn chi phí PHẢI trừ credit ở phía máy chủ theo giao dịch nguyên tử (transaction), chống race condition (dùng khoá hàng hoặc ràng buộc DB), và có idempotency key.
7. **Quyền riêng tư của nội dung do người dùng tạo.** Prompt, ảnh, video, file tải lên là dữ liệu của người dùng. Mặc định riêng tư, KHÔNG ĐƯỢC công khai hay dùng để huấn luyện mô hình nếu chưa có sự đồng ý rõ ràng và có thể rút lại. Phân quyền truy cập từng sản phẩm tạo ra (chống IDOR). Dùng URL ký có thời hạn cho file.
8. **Gửi dữ liệu cho nhà cung cấp mô hình bên ngoài** là chuyển dữ liệu cho bên xử lý/bên thứ ba: PHẢI có thỏa thuận, chỉ gửi dữ liệu tối thiểu, nêu trong chính sách quyền riêng tư (mục 15 và 17).
9. **Kiểm duyệt nội dung và báo cáo lạm dụng.** Hệ thống cho phép tạo và chia sẻ nội dung PHẢI có cách báo cáo vi phạm hiệu quả và quy trình xử lý. Bảo vệ người dùng khỏi quấy rối, doxxing, nội dung gây hại.
10. **Đặc biệt thận trọng với nội dung giả mạo người thật** (deepfake giọng nói, khuôn mặt): có điều khoản sử dụng, cơ chế ngăn lạm dụng, và ghi nhận nguồn gốc nội dung khi có thể.
11. **Ghi log và giám sát** mức sử dụng bất thường theo tài khoản (đột biến yêu cầu, hành vi cào dữ liệu, dò prompt).

---

## 15. QUYỀN RIÊNG TƯ: NGUYÊN TẮC THIẾT KẾ

Nguyên tắc dưới đây dựa trên khung quyền riêng tư của W3C và hướng dẫn cho lập trình viên web của MDN. AI PHẢI áp dụng ngay từ giai đoạn thiết kế (privacy by design).

### 15.1 Giảm thiểu dữ liệu
- Chỉ thu thập dữ liệu **cần thiết** để người dùng đạt mục tiêu của họ hoặc đúng với mong muốn của họ.
- Hỏi ít trường nhất có thể. Cho phép dùng dịch vụ **không cần tạo tài khoản** khi có thể (ví dụ thanh toán với tư cách khách).
- Không thu thập dữ liệu "phòng khi cần sau này".
- Nên dùng dữ liệu đã **khử nhận dạng (de-identified)** hoặc tổng hợp (aggregate) cho phân tích, thay vì dữ liệu cá nhân.
- Ví dụ: một ô email còn tiết lộ rằng địa chỉ đó nhận diện người dùng xuyên nhiều trang. Dùng email riêng cho từng ngữ cảnh khi có thể (email ẩn/alias).

### 15.2 Giới hạn mục đích
- Khi xin dữ liệu hoặc quyền, PHẢI nêu rõ **mục đích** sử dụng.
- KHÔNG ĐƯỢC dùng dữ liệu cho mục đích khác với mục đích đã nêu (không dùng "thứ cấp") nếu chưa được đồng ý.
- Dữ liệu thu để bảo vệ người dùng (an ninh, chống gian lận) PHẢI được tách riêng và KHÔNG ĐƯỢC dùng để tăng trưởng dịch vụ hay quảng cáo.

### 15.3 Minh bạch
- Giải thích bằng **ngôn ngữ dễ hiểu**: ai truy cập dữ liệu, dữ liệu gì (kể cả suy luận từ dữ liệu), dùng để làm gì, đúng ngữ cảnh khi xin.
- Cung cấp thông tin ở cả dạng người đọc được và dạng máy đọc được khi có thể.
- Cơ chế nhận diện người dùng (cookie, định danh) PHẢI hiển thị và kiểm soát được.

### 15.3b Chính sách quyền riêng tư (PHẢI có)
Công bố chính sách, dễ tìm (liên kết ở chân trang và ở nơi thu thập dữ liệu), nêu rõ:
1. Thu thập những dữ liệu cá nhân nào.
2. Dùng để làm gì (từng mục đích).
3. Biện pháp bảo vệ dữ liệu.
4. Chia sẻ với bên thứ ba nào, cam kết xin đồng ý trước khi chia sẻ khi pháp luật yêu cầu.
5. Thời gian lưu giữ trước khi xoá.
6. Cách người dùng xem, sửa, xuất, xoá dữ liệu và rút lại đồng ý.
7. Thông tin liên hệ bộ phận phụ trách dữ liệu.
8. Việc chuyển dữ liệu ra nước ngoài (nếu có).

### 15.4 Lưu giữ và xoá
- Mỗi loại dữ liệu PHẢI có **thời hạn lưu giữ** xác định.
- PHẢI xoá dữ liệu khi không còn cần thiết hoặc khi người dùng yêu cầu (và không có nghĩa vụ pháp lý phải giữ).
- Việc xoá PHẢI lan tới bản sao lưu, bản sao, nhà cung cấp xử lý theo chu kỳ hợp lý.
- Hồ sơ vi phạm dữ liệu và hồ sơ đồng ý có thể phải lưu lâu hơn theo luật (mục 17).

### 15.5 Quyền của người dùng với dữ liệu của họ
PHẢI cung cấp (và làm cho dễ như lúc cung cấp dữ liệu):
- **Truy cập** dữ liệu của mình.
- **Chỉnh sửa** dữ liệu sai.
- **Xoá** dữ liệu.
- **Xuất/di chuyển** dữ liệu (định dạng phổ biến như JSON, CSV).
- **Rút lại đồng ý, hạn chế, phản đối** xử lý.
- Quyền không bị ra quyết định hoàn toàn tự động gây hậu quả đáng kể.

Cung cấp trang tài khoản "Quyền riêng tư và dữ liệu" với các nút tương ứng. Xác minh danh tính người yêu cầu trước khi trả dữ liệu.

### 15.6 Đồng ý (consent)
- Thiết kế yêu cầu đồng ý để **hiểu ý định thật** của người dùng, KHÔNG ĐƯỢC thiết kế để tối đa hoá số lượng đồng ý.
- Đồng ý PHẢI **rõ ràng, cụ thể theo từng mục đích, tự nguyện, có thể chứng minh**.
- KHÔNG ĐƯỢC tích sẵn ô đồng ý (mặc định đồng ý) hay dùng giao diện gây hiểu lầm giữa đồng ý và từ chối.
- KHÔNG ĐƯỢC gộp nhiều mục đích vào một đồng ý duy nhất. KHÔNG ĐƯỢC bắt đồng ý với việc xử lý không cần thiết để cung cấp dịch vụ làm điều kiện sử dụng.
- Nút "Từ chối" PHẢI nổi bật và dễ bấm như nút "Đồng ý" (cùng cấp độ, cùng số bước).
- PHẢI lưu **bằng chứng đồng ý**: ai, khi nào, nội dung/phiên bản văn bản đã hiển thị, mục đích, cách đồng ý.
- Rút lại đồng ý PHẢI dễ như cho đồng ý (cùng số bước), có chỗ xem lại các đồng ý hiện có.
- Hạn chế làm gián đoạn: xin đồng ý đúng ngữ cảnh, khi người dùng thực hiện hành động liên quan, không bật popup liên tục.
- Tôn trọng tín hiệu từ chối toàn cục của trình duyệt (như **Global Privacy Control**) khi có.
- Đồng ý của người này KHÔNG thay thế đồng ý của người khác (ví dụ ảnh có nhiều người, danh bạ tải lên).

### 15.7 Không trả đũa
KHÔNG ĐƯỢC trả đũa người dùng từ chối chia sẻ dữ liệu không cần thiết hoặc thực hiện quyền của họ: không làm quy trình rút lại đồng ý khó hơn cho đồng ý, không dùng đe doạ hay thủ thuật để họ đổi ý, không chặn dịch vụ không phụ thuộc vào dữ liệu đó. Có thể ngừng dịch vụ khi dữ liệu thiết yếu để vận hành dịch vụ bị từ chối.

### 15.8 Thông tin nhạy cảm và người dễ bị tổn thương
- Không giả định loại dữ liệu nào "không nhạy cảm". Độ nhạy cảm phụ thuộc người và ngữ cảnh.
- Dữ liệu nhạy cảm cần mức bảo vệ cao hơn: vị trí chính xác, sinh trắc học, tài chính, sức khoẻ, danh tính, hình ảnh giấy tờ, thông tin trẻ em.
- Người dùng có thể ở trạng thái dễ bị tổn thương (trẻ em, người cao tuổi, người trong quan hệ quyền lực không cân bằng). Thiết kế mặc định bảo vệ nhiều hơn cho nhóm này.
- Nếu dịch vụ có thể có người dưới 18 tuổi, PHẢI có cơ chế phù hợp về xác minh độ tuổi và đồng ý của người giám hộ theo quy định (mục 17), nhưng không thu thập thêm dữ liệu nhạy cảm quá mức chỉ để xác minh.

### 15.9 Chống thiết kế lừa đảo (dark patterns)
KHÔNG ĐƯỢC dùng: nút huỷ bị giấu, đếm ngược giả, tích sẵn đăng ký nhận tin/chia sẻ dữ liệu, ngôn ngữ làm xấu hổ khi từ chối ("Không, tôi không muốn tiết kiệm"), luồng huỷ gói phức tạp hơn luồng đăng ký, hoặc đổi nghĩa của nút. Có nhiều người độc lập review giao diện để phát hiện mẫu lừa đảo vô ý.

---

## 16. THEO DÕI NGƯỜI DÙNG, COOKIE VÀ BÊN THỨ BA

### 16.1 Cookie và lưu trữ phía trình duyệt
- Phân loại: **thiết yếu** (phiên, bảo mật, giỏ hàng) không cần xin đồng ý để vận hành; **phân tích, quảng cáo, cá nhân hoá** cần đồng ý trước khi đặt nếu luật yêu cầu hoặc người dùng chưa đồng ý.
- KHÔNG ĐƯỢC đặt cookie không thiết yếu trước khi người dùng đồng ý (khi áp dụng).
- Có bảng cookie công khai: tên, mục đích, thời hạn, bên đặt.
- Thời hạn cookie ngắn nhất có thể.

### 16.2 Nhận diện và theo dõi
- Chỉ dùng kỹ thuật theo dõi dựa trên tiêu chuẩn **hiển thị và kiểm soát được** (cookie, lưu trữ trình duyệt). KHÔNG ĐƯỢC dùng **fingerprinting** (vân tay trình duyệt/thiết bị) hay kỹ thuật theo dõi ẩn để nhận diện người dùng.
- Nhận diện trong cùng một trang (ví dụ giữ đăng nhập) là hợp lý. **Theo dõi xuyên ngữ cảnh/xuyên trang** (cross-context) chỉ khi người dùng chủ động muốn và kiểm soát được, ví dụ đăng nhập qua nhà cung cấp danh tính mà họ chọn.
- Hạn chế cookie bên thứ ba. Trình duyệt hiện đại thường chặn theo dõi, nên thiết kế không phụ thuộc vào chúng.

### 16.3 Dịch vụ bên thứ ba (analytics, quảng cáo, chat, bản đồ, font, CDN, nền tảng AI)
- Chỉ nhúng bên thứ ba khi thật cần. Mỗi script bên thứ ba là rủi ro bảo mật và quyền riêng tư.
- Bên chủ website (bên thứ nhất) **chịu trách nhiệm** về dữ liệu thu qua các script nhúng trên trang của mình, dù bên thứ ba xử lý.
- PHẢI có hợp đồng/thoả thuận xử lý dữ liệu, mục đích giới hạn, cấm chia sẻ tiếp (mục 17).
- Ưu tiên phân tích ưu tiên quyền riêng tư: ẩn IP, không dùng định danh xuyên trang, dữ liệu tổng hợp.
- Tự lưu (self-host) font, script nếu có thể để tránh rò rỉ IP người dùng.
- Dùng thuộc tính `rel="noopener noreferrer"` cho liên kết ra ngoài, `referrerpolicy` phù hợp cho tài nguyên bên thứ ba.
- Thông tin truyền sang bên thứ ba qua URL (query string) PHẢI không chứa dữ liệu cá nhân.

### 16.4 Thông báo và quyền của trình duyệt
- Chỉ xin quyền thông báo, vị trí, camera, micro **đúng ngữ cảnh**, khi người dùng thực hiện hành động cần đến, nêu rõ loại thông tin sẽ nhận hoặc lý do. KHÔNG ĐƯỢC xin ngay khi vừa vào trang.
- Chỉ gửi thông báo về nội dung người dùng đã yêu cầu. Cho tắt dễ dàng.

---

## 17. TUÂN THỦ PHÁP LUẬT VIỆT NAM (CẬP NHẬT ĐẾN 12/2026)

Lưu ý: tóm tắt kỹ thuật cho người phát triển, dựa trên các bản tin pháp lý chuyên nghiệp. Luôn đối chiếu văn bản gốc và hỏi luật sư cho trường hợp cụ thể.

### 17.1 Khung pháp lý chính
| Văn bản | Nội dung | Hiệu lực |
|---|---|---|
| Luật Bảo vệ dữ liệu cá nhân (Luật số 91/2025/QH15) | Quyền và nghĩa vụ về dữ liệu cá nhân | Từ 01/01/2026 |
| Nghị định 356/2025/NĐ-CP | Hướng dẫn chi tiết thi hành Luật, thay thế Nghị định 13/2023/NĐ-CP | Từ 01/01/2026 |
| Nghị định 330/2026/NĐ-CP | Xử phạt vi phạm hành chính về an ninh mạng và bảo vệ dữ liệu cá nhân, không có thời gian chuyển tiếp | Từ 19/08/2026 |
| Luật An ninh mạng (Luật số 116/2025/QH15) | Bảo đảm an ninh mạng | Đã được ban hành ngày 10/12/2025; kiểm tra ngày hiệu lực và nghị định hướng dẫn hiện hành |

Nghị định 13/2023/NĐ-CP đã bị thay thế. KHÔNG ĐƯỢC viện dẫn nó như quy định hiện hành.

### 17.2 Phân loại dữ liệu cá nhân (theo Nghị định 356)
- **Dữ liệu cá nhân cơ bản**: thông tin định danh thông thường (họ tên, ngày sinh, giới tính, địa chỉ, số điện thoại, email...). So với Nghị định 13, đã loại khỏi nhóm cơ bản: dữ liệu về hoạt động và lịch sử hoạt động trên không gian mạng; mã số thuế cá nhân; số bảo hiểm xã hội; số thẻ bảo hiểm y tế.
- **Dữ liệu cá nhân nhạy cảm**: mở rộng, gồm **dữ liệu theo dõi hành vi**, hoạt động sử dụng dịch vụ viễn thông, mạng xã hội, truyền thông trực tuyến và dịch vụ khác trên không gian mạng; **tình trạng sức khoẻ**; tên đăng nhập và mật khẩu tài khoản định danh điện tử; **hình ảnh căn cước công dân/chứng minh nhân dân**; thông tin tài khoản ngân hàng, thẻ ngân hàng, lịch sử giao dịch tài chính; cùng các nhóm nhạy cảm khác theo luật (vị trí, sinh trắc học...).

Hệ quả cho thiết kế: nhật ký hành vi người dùng, lịch sử sử dụng dịch vụ và dữ liệu theo dõi trên website thường thuộc nhóm nhạy cảm. Áp dụng mức bảo vệ cao.

### 17.3 Yêu cầu về đồng ý
- Đồng ý PHẢI **rõ ràng và có thể kiểm chứng**: PHẢI lưu lại được thời điểm và nội dung đã đồng ý.
- KHÔNG ĐƯỢC thiết lập **mặc định đồng ý**, và KHÔNG ĐƯỢC tạo chỉ dẫn không rõ ràng gây hiểu nhầm giữa đồng ý và không đồng ý.
- Hình thức đồng ý hợp lệ gồm cả đồng ý qua cuộc gọi ghi âm, thư điện tử, trên trang thông tin điện tử/nền tảng/ứng dụng có thiết lập kỹ thuật xin đồng ý.

Triển khai: bảng `consents` lưu `user_id`, `purpose`, `granted`, `timestamp`, `policy_version`, `channel`, `ip` (cân nhắc mức tối thiểu), không ghi đè mà thêm bản ghi mới khi thay đổi.

### 17.4 Thực hiện quyền của chủ thể dữ liệu (thời hạn theo Nghị định 356)
Doanh nghiệp PHẢI xây dựng quy trình, thủ tục, biểu mẫu rõ ràng để người dùng thực hiện quyền, với thời hạn:

| Yêu cầu | Thời hạn phản hồi | Thời hạn thực hiện | Nếu cần phối hợp bên xử lý/bên thứ ba | Gia hạn |
|---|---|---|---|---|
| Rút lại đồng ý, hạn chế, phản đối xử lý | 2 ngày làm việc | 15 ngày | 20 ngày | 1 lần, tối đa 15 ngày |
| Xem, chỉnh sửa hoặc yêu cầu chỉnh sửa/cung cấp dữ liệu | 10 ngày | 15 ngày | | 1 lần, tối đa 10 ngày |
| Xoá dữ liệu | 20 ngày | 30 ngày | | 1 lần, tối đa 20 ngày |
| Thực hiện biện pháp bảo vệ dữ liệu cá nhân | 15 ngày | Không áp dụng | | 1 lần, tối đa 15 ngày |

Triển khai: có hệ thống **phiếu yêu cầu quyền** (ticket) với mã theo dõi, trạng thái, hạn xử lý tự động nhắc, và log xử lý.

### 17.5 Chuyển giao và xử lý dữ liệu
- Chuyển cho bên xử lý hoặc bên thứ ba: PHẢI có **thỏa thuận** với bên nhận nêu rõ mục đích, chủ thể dữ liệu, loại dữ liệu, thời hạn xử lý, việc xoá dữ liệu, cơ sở pháp lý, trách nhiệm các bên.
- Chuyển **dữ liệu nhạy cảm**: PHẢI áp dụng biện pháp bảo mật vật lý, mã hoá hoặc ẩn danh trong quá trình chuyển.
- Chuyển dữ liệu **có thu phí**: cần đồng ý chính xác, rõ ràng theo từng lần chuyển và có thỏa thuận trước.
- Trao đổi trên sàn dữ liệu: dữ liệu phải được khử nhận dạng trước.
- Chuyển dữ liệu **xuyên biên giới** (ví dụ dùng nhà cung cấp AI/cloud ở nước ngoài): có thể phải lập hồ sơ đánh giá tác động chuyển dữ liệu xuyên biên giới. Kiểm tra với luật sư và nhà cung cấp.

### 17.6 Hồ sơ đánh giá tác động và nhân sự bảo vệ dữ liệu
- Tổ chức xử lý dữ liệu cá nhân có thể phải lập **hồ sơ đánh giá tác động xử lý dữ liệu (DPIA)** và **đánh giá tác động chuyển dữ liệu xuyên biên giới (CTIA)** theo mẫu của Nghị định 356, nộp cơ quan có thẩm quyền (Cục An ninh mạng và phòng, chống tội phạm sử dụng công nghệ cao, Bộ Công an) để xem xét, kèm sơ đồ luồng dữ liệu, và cập nhật định kỳ.
- Phải có **nhân sự hoặc bộ phận bảo vệ dữ liệu cá nhân** (DPO/DPD) hoặc thuê dịch vụ chuyên nghiệp, đáp ứng điều kiện năng lực.
- **Miễn trừ**: hộ kinh doanh và doanh nghiệp siêu nhỏ được miễn trừ các nghĩa vụ này; doanh nghiệp nhỏ và doanh nghiệp khởi nghiệp được miễn trong 5 năm từ 01/01/2026. **Không được miễn trừ** nếu kinh doanh dịch vụ xử lý dữ liệu cá nhân, trực tiếp xử lý dữ liệu cá nhân nhạy cảm, hoặc xử lý tích luỹ từ 100 nghìn chủ thể dữ liệu trở lên.

Hệ quả cho dự án: dịch vụ xử lý dữ liệu nhạy cảm (hình ảnh, hành vi, thanh toán) PHẢI xác định với chuyên gia pháp lý xem có thuộc diện miễn trừ hay không, không tự giả định.

### 17.7 Thông báo vi phạm dữ liệu
- Khi xảy ra vi phạm quy định bảo vệ dữ liệu cá nhân, PHẢI thông báo cho cơ quan có thẩm quyền theo quy định.
- Với **dữ liệu vị trí và dữ liệu sinh trắc học**, ngoài thông báo cơ quan chức năng còn PHẢI thông báo cho chủ thể dữ liệu **trong 72 giờ** kể từ khi phát hiện vi phạm, hoặc thông báo công khai và gửi cho chủ thể ngay khi có thể.
- Hồ sơ vi phạm lưu tối thiểu **5 năm** sau khi khắc phục.
- Chuẩn bị sẵn mẫu thông báo và quy trình trong kế hoạch ứng phó sự cố (mục 12.3).

### 17.8 Kiểm tra và xử phạt
- Cơ quan có thẩm quyền có thể kiểm tra thường xuyên hoặc đột xuất. Nghị định 330/2026 đã có cơ chế xử phạt hành chính và áp dụng ngay.
- Doanh nghiệp nên có chương trình tuân thủ: đánh giá hiện trạng, chính sách và mẫu đồng ý, quy trình xử lý yêu cầu quyền, quy trình thẩm định nhà cung cấp, chính sách lưu giữ và xoá, quy trình ứng phó sự cố, sơ đồ luồng dữ liệu, đào tạo nhân sự, đánh giá định kỳ.

### 17.9 Dữ liệu trẻ em
Nếu dịch vụ có thể xử lý dữ liệu của trẻ em: luật có quy định riêng, gồm việc xác minh độ tuổi và đồng ý của người giám hộ, và Nghị định 330 có quy định cụ thể thêm. PHẢI kiểm tra văn bản hiện hành và hỏi luật sư trước khi thu thập, và KHÔNG ĐƯỢC thu thập nhiều hơn mức cần thiết.

---

## 18. CHECKLIST TRƯỚC KHI TRẢ KẾT QUẢ

AI PHẢI duyệt toàn bộ. Mục nào không đạt thì sửa trước khi giao.

### Xác thực và phiên
- [ ] Mật khẩu: tối thiểu 15 ký tự (hoặc 8 nếu có MFA), cho phép 64+, không ép quy tắc thành phần, không ép đổi định kỳ, có kiểm tra danh sách mật khẩu bị lộ.
- [ ] Mật khẩu băm bằng Argon2id/bcrypt/scrypt có salt.
- [ ] Giới hạn tốc độ đăng nhập, thông báo lỗi chung chung, MFA cho tài khoản quản trị.
- [ ] Cookie phiên có `Secure`, `HttpOnly`, `SameSite`; phiên có hết hạn; có chống CSRF.
- [ ] Token đặt lại mật khẩu: ngẫu nhiên, một lần, hết hạn ngắn.

### Phân quyền và dữ liệu
- [ ] Mọi endpoint kiểm tra quyền ở máy chủ; chống IDOR; từ chối mặc định.
- [ ] Không tin trường `role`, `userId`, `price`, `credits` từ client.
- [ ] Mọi truy vấn DB dùng tham số hoá; tài khoản DB quyền tối thiểu.
- [ ] Dữ liệu hiển thị được mã hoá đầu ra; không dùng `innerHTML`/`eval` với dữ liệu không đáng tin.
- [ ] Upload: danh sách trắng, kiểm tra nội dung thật, đổi tên, ngoài webroot, không thực thi, giới hạn kích thước.
- [ ] SSRF: URL do người dùng cung cấp được kiểm tra, chặn dải IP nội bộ.

### Cấu hình và hạ tầng
- [ ] HTTPS toàn site, HSTS, TLS 1.2+.
- [ ] Đủ header: CSP, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, `frame-ancestors`.
- [ ] CORS theo danh sách origin cụ thể.
- [ ] Debug tắt ở production; lỗi chung chung; không lộ stack trace, phiên bản.
- [ ] Không có bí mật trong mã nguồn, log, client; có quét bí mật trong CI.
- [ ] Cổng không cần thiết đã đóng; DB và quản trị không mở công khai.
- [ ] Phụ thuộc được ghim bằng lockfile, đã quét lỗ hổng; script CDN có SRI.
- [ ] Có sao lưu 3-2-1, mã hoá, đã thử khôi phục.
- [ ] Có log bảo mật, cảnh báo bất thường, kế hoạch ứng phó sự cố.
- [ ] Có giới hạn tốc độ cho API và endpoint tốn tài nguyên; thao tác trừ credit là nguyên tử.

### Quyền riêng tư và pháp lý
- [ ] Chỉ thu thập dữ liệu cần thiết; mỗi loại dữ liệu có mục đích và thời hạn lưu giữ.
- [ ] Có chính sách quyền riêng tư đầy đủ, ngôn ngữ dễ hiểu, dễ tìm.
- [ ] Đồng ý: không tích sẵn, theo từng mục đích, lưu bằng chứng, rút lại dễ như cho.
- [ ] Từ chối cookie không thiết yếu dễ như chấp nhận; không đặt cookie không thiết yếu trước khi đồng ý.
- [ ] Người dùng truy cập, sửa, xuất, xoá được dữ liệu; có quy trình và hạn xử lý theo luật.
- [ ] Bên thứ ba có thoả thuận xử lý dữ liệu; chỉ gửi dữ liệu tối thiểu.
- [ ] Không dùng fingerprinting hay theo dõi ẩn; tôn trọng tín hiệu từ chối như GPC.
- [ ] Xác định rõ dữ liệu nhạy cảm và áp dụng mức bảo vệ cao hơn; đã xem xét DPIA/CTIA, DPO, miễn trừ.
- [ ] Có quy trình thông báo vi phạm (72 giờ với dữ liệu vị trí và sinh trắc học khi áp dụng).
- [ ] Không dùng thiết kế lừa đảo; không trả đũa người từ chối chia sẻ dữ liệu.

### Cuối cùng
- [ ] Đã nêu rõ giả định và rủi ro còn lại trong câu trả lời.

---

## 19. LỜI KHUYÊN CŨ CẦN THAY THẾ

Một số tài liệu bảo mật cũ còn lưu hành chứa hướng dẫn đã lỗi thời. AI KHÔNG ĐƯỢC làm theo, mà dùng cách thay thế:

| Lời khuyên cũ | Vấn đề | Cách làm hiện nay |
|---|---|---|
| Đổi mật khẩu mỗi tháng | Khiến người dùng chọn mật khẩu yếu, dễ đoán | Không ép đổi định kỳ; chỉ đổi khi nghi bị lộ |
| Bắt buộc chữ hoa, số, ký tự đặc biệt, bắt đầu bằng ký tự đặc biệt | Dẫn đến mật khẩu có quy luật dễ đoán | Ưu tiên độ dài (cụm từ), kiểm tra danh sách mật khẩu bị lộ |
| Chỉ cần SSL cho trang đăng nhập | Phần còn lại lộ phiên và dữ liệu | HTTPS/TLS toàn site, HSTS |
| Dùng `chmod 0666` cho file upload, chặn thực thi bằng `.htaccess` cũ | Quyền ghi rộng, cấu hình lỗi thời, dễ sai | Lưu ngoài webroot hoặc object storage, tên ngẫu nhiên, không thực thi, phân phối qua tầng trung gian |
| Chặn bằng danh sách đen đuôi file | Dễ lách | Danh sách trắng và kiểm tra nội dung thật |
| Chỉ làm sạch đầu vào để chống XSS | Dễ sót | Mã hoá đầu ra theo ngữ cảnh + CSP |
| Câu hỏi bảo mật khi khôi phục tài khoản | Dễ đoán, dễ lộ | Token qua email, passkey, MFA |
| Dựa vào `X-XSS-Protection`, `Expect-CT` | Đã lỗi thời | CSP, bỏ hoặc đặt `X-XSS-Protection: 0` |
| Công cụ quét cũ (Xenotix...) làm chuẩn | Có thể đã ngừng phát triển | OWASP ZAP, Burp Suite, SAST/SCA hiện hành |
| Nghị định 13/2023 là quy định hiện hành | Đã bị thay thế | Luật BVDLCN 2025 + Nghị định 356/2025 + Nghị định 330/2026 |

---

## 20. LỖI CẦN TRÁNH (ANTI-PATTERNS)

| KHÔNG ĐƯỢC làm | Làm thay thế |
|---|---|
| Nối chuỗi SQL với đầu vào | Truy vấn tham số hoá |
| Chỉ ẩn nút admin ở giao diện | Kiểm tra quyền ở máy chủ cho mọi yêu cầu |
| Tin `userId` hoặc `role` gửi từ client | Lấy danh tính từ phiên xác thực phía máy chủ |
| Lưu mật khẩu bằng MD5/SHA-256 thuần hoặc dạng rõ | Argon2id/bcrypt/scrypt |
| Khoá API trong code front-end hoặc repo | Giữ ở server, biến môi trường, secret manager |
| Hiển thị stack trace cho người dùng | Lỗi chung chung + mã tham chiếu, chi tiết vào log |
| Bật debug ở production | Tắt debug |
| `Access-Control-Allow-Origin: *` kèm credentials | Danh sách origin cụ thể |
| `innerHTML` với dữ liệu người dùng hoặc đầu ra AI | `textContent`, làm sạch bằng thư viện, sandbox |
| Lưu token đăng nhập trong `localStorage` | Cookie `HttpOnly; Secure; SameSite` |
| Dựa vào đuôi file để cho phép upload | Kiểm tra nội dung thật, tên ngẫu nhiên, lưu riêng |
| Mở cổng DB, SSH, Redis ra Internet | Mạng riêng, VPN, danh sách IP cho phép |
| Không kiểm thử khôi phục bản sao lưu | Thử khôi phục định kỳ |
| Trừ credit ở client hoặc không có transaction | Trừ ở server trong transaction, chống race condition |
| Ô đồng ý tích sẵn, từ chối khó hơn đồng ý | Đồng ý chủ động, hai nút ngang hàng |
| Thu thập mọi dữ liệu "phòng khi cần" | Chỉ thu thập dữ liệu cần cho mục đích đã nêu |
| Giữ dữ liệu vô thời hạn | Thời hạn lưu giữ và xoá tự động |
| Theo dõi bằng fingerprinting | Cookie hiển thị và kiểm soát được, có đồng ý |
| Tự xây mật mã/xác thực "cho nhanh" | Thư viện chuẩn đã được kiểm chứng |
| Cài thư viện không rõ nguồn, không ghim phiên bản | Nguồn chính thức, lockfile, quét lỗ hổng |
| Đưa nội dung người dùng vào prompt rồi để mô hình quyết định quyền | Kiểm tra quyền ở mã máy chủ, coi nội dung là dữ liệu |

---

## 21. TIÊU CHÍ ĐÁNH GIÁ ĐẦU RA

Một hệ thống/đoạn code đạt yêu cầu khi thoả mãn **tất cả**:
1. Không có lỗ hổng thuộc OWASP Top 10 mà checklist mục 18 có thể phát hiện.
2. Mọi quyết định truy cập được thực thi ở máy chủ, thử đổi ID hoặc cookie không xem được dữ liệu người khác.
3. Không có bí mật trong mã nguồn, log, hoặc phía client.
4. Dữ liệu nhạy cảm được mã hoá khi lưu và khi truyền.
5. Người dùng biết dữ liệu nào được thu thập, để làm gì, và có thể xem, sửa, xuất, xoá, rút đồng ý dễ dàng.
6. Có sao lưu đã thử khôi phục, log bảo mật, cảnh báo và kế hoạch ứng phó sự cố.
7. Tuân thủ các yêu cầu pháp lý Việt Nam hiện hành hoặc đã nêu rõ phần cần chuyên gia pháp lý xác nhận.

---

## 22. TÀI LIỆU THAM KHẢO

- ADC Software: Những quy tắc bảo mật website cơ bản. https://adcvietnam.net/nhung-quy-tac-bao-mat-website-co-ban-can-biet
- Trần Lê Group: 7 nguyên tắc bảo mật website. https://www.tranlegroup.com/7-nguyen-tac-bao-mat-website-tvc-3-tv-1208.aspx
- W3C: Privacy Principles. https://www.w3.org/TR/privacy-principles/
- MDN: Privacy primer. https://developer.mozilla.org/en-US/docs/Web/Privacy/Privacy_primer
- OWASP: Top 10 (2025). https://owasp.org/Top10/2025/0x00_2025-Introduction/
- OWASP: HTTP Security Response Headers Cheat Sheet. https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html
- OWASP: Secure Headers Project. https://secure-headers-project.owasp.org/response-headers/
- NIST: SP 800-63B-4 Digital Identity Guidelines, Authentication. https://pages.nist.gov/800-63-4/sp800-63b.html
- EY Việt Nam: Tin nhanh pháp lý tháng 3/2026 về Nghị định 356/2025/NĐ-CP. https://www.ey.com/content/dam/ey-unified-site/ey-com/vi-vn/technical/tax/documents/ey-vietnam-legal-alert-march-2026-decree-no356-2025-nd-cp-providing-detailed-guidance-for-implementation-of-personal-data-protection-law-viet.pdf
- EY Việt Nam: Nghị định 330/2026/NĐ-CP về xử phạt. https://www.ey.com/content/dam/ey-unified-site/ey-com/vi-vn/technical/tax/documents/ey-vn-decree-330-providing-sanctions-for-personal-data-protection.pdf
- PwC Việt Nam: Quy định mới về bảo vệ dữ liệu cá nhân. https://www.pwc.com/vn/vn/publications/legal-news-brief/20260128-new-rules-personal-data-protection.html
- Thư viện Pháp luật: Nghị định 356/2025/NĐ-CP. https://thuvienphapluat.vn/van-ban/quyen-dan-su/nghi-dinh-356-2025-nd-cp-huong-dan-luat-bao-ve-du-lieu-ca-nhan-687428.aspx
