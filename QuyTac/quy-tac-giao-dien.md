# HƯỚNG DẪN THIẾT KẾ GIAO DIỆN WEBSITE (UI/UX) DÀNH CHO AI

Tài liệu này là bộ quy tắc để AI tuân theo khi thiết kế hoặc viết code giao diện website/web app. Mọi quy tắc đều cụ thể, có thể kiểm tra được.

---

## 0. CÁCH ĐỌC VÀ ÁP DỤNG TÀI LIỆU

### 0.1 Mức độ ưu tiên của quy tắc
- **PHẢI**: bắt buộc. Không được bỏ qua.
- **NÊN**: áp dụng mặc định. Chỉ bỏ qua khi có lý do rõ ràng và ghi chú lý do.
- **KHÔNG ĐƯỢC**: cấm tuyệt đối.
- **CÓ THỂ**: tuỳ chọn.

### 0.2 Thứ tự ưu tiên khi các quy tắc mâu thuẫn
1. Yêu cầu rõ ràng của người dùng cho dự án hiện tại.
2. Khả năng tiếp cận (accessibility) và an toàn.
3. Khả dụng (người dùng hoàn thành được mục tiêu).
4. Hiệu năng.
5. Thẩm mỹ và thương hiệu.

### 0.3 Quy trình AI PHẢI làm theo cho mỗi nhiệm vụ giao diện
1. Xác định **người dùng mục tiêu** và **mục tiêu chính của trang** (một mục tiêu duy nhất).
2. Xác định **hành động chính (primary action)** của trang. Mỗi trang chỉ có một.
3. Liệt kê nội dung cần có, sắp theo thứ tự ưu tiên.
4. Chọn bố cục (mục 3), rồi áp dụng design tokens (mục 4).
5. Dựng các component theo đặc tả (mục 8), đủ mọi trạng thái (mục 9).
6. Kiểm tra responsive, accessibility, hiệu năng (mục 10, 11, 12).
7. Chạy checklist cuối (mục 15) trước khi trả kết quả.

### 0.4 Khi thiếu thông tin
- Nếu thiếu thông tin nhỏ: chọn mặc định theo tài liệu này và nêu giả định trong một dòng.
- Nếu thiếu thông tin quyết định cấu trúc sản phẩm (đối tượng người dùng, mục tiêu trang): hỏi lại một câu ngắn trước khi làm.

---

## 1. NGUYÊN TẮC CỐT LÕI

1. **Phục vụ mục tiêu người dùng.** Mọi phần tử trên trang PHẢI có mục đích. Phần tử không phục vụ mục tiêu thì xoá.
2. **Một trang, một mục tiêu, một hành động chính.** Chỉ một nút nổi bật nhất trong mỗi vùng màn hình.
3. **Giảm tải nhận thức.** Ít lựa chọn, ít chữ, ít màu, ít font hơn thì tốt hơn.
4. **Quen thuộc hơn sáng tạo.** Theo quy ước phổ biến: logo bấm về trang chủ, giỏ hàng ở góc phải trên, ô tìm kiếm ở header, menu ở đầu trang. Chỉ phá quy ước khi có lý do rõ ràng.
5. **Nhất quán tuyệt đối.** Cùng một loại phần tử thì cùng một giao diện và cùng một hành vi trên toàn site.
6. **Luôn phản hồi.** Mọi hành động của người dùng PHẢI có phản hồi nhìn thấy được.
7. **Cho phép sửa sai.** Hành động có rủi ro PHẢI có xác nhận hoặc hoàn tác.
8. **Dùng được cho mọi người.** Accessibility là yêu cầu bắt buộc, không phải tính năng thêm.
9. **Nhanh là một phần của giao diện.** Hiệu năng ảnh hưởng trực tiếp đến trải nghiệm.
10. **Dùng nội dung thật khi thiết kế.** KHÔNG ĐƯỢC dùng lorem ipsum cho sản phẩm cuối. Kiểm tra tiêu đề dài, tên dài, tiếng Việt có dấu, dữ liệu rỗng.

---

## 2. TỪ VỰNG UX CẦN HIỂU ĐÚNG

| Thuật ngữ | Nghĩa | Áp dụng |
|---|---|---|
| Visual hierarchy | Thứ tự quan trọng nhìn thấy | Dùng cỡ chữ, độ đậm, tương phản, khoảng cách |
| Proximity | Gần nhau là liên quan | Khoảng cách trong nhóm nhỏ hơn giữa các nhóm |
| Progressive disclosure | Hiện thông tin từng bước | Form dài chia bước, chi tiết phụ ẩn sau một lần bấm |
| Cognitive load | Công sức tinh thần người dùng cần bỏ ra | Giảm lựa chọn, giảm chữ, giảm yếu tố nhiễu |
| CTA | Nút kêu gọi hành động | Một CTA chính mỗi vùng |
| Skeleton | Khung giả hiển thị khi đang tải | Dùng cho danh sách, card, bảng |
| Design token | Biến lưu giá trị thiết kế (màu, cỡ chữ, khoảng cách) | Mọi giá trị giao diện lấy từ token |

---

## 3. BỐ CỤC VÀ PHÂN CẤP THỊ GIÁC

### 3.1 Quy tắc phân cấp
- PHẢI tạo phân cấp bằng cỡ chữ, độ đậm, tương phản và khoảng cách. KHÔNG chỉ dùng một yếu tố.
- Nội dung quan trọng nhất PHẢI nằm ở màn hình đầu tiên (above the fold).
- Mỗi trang PHẢI có đúng **một thẻ `h1`**.
- Thứ tự heading PHẢI tuần tự (`h1` → `h2` → `h3`), không nhảy cấp.
- Trong mỗi vùng màn hình, chỉ **một phần tử** có độ nổi bật cao nhất.

### 3.2 Nhóm và khoảng cách (Proximity)
- Phần tử liên quan PHẢI đặt gần nhau; phần tử không liên quan PHẢI tách xa.
- Khoảng cách trong một nhóm PHẢI nhỏ hơn khoảng cách giữa các nhóm. Ví dụ: 8px trong nhóm, 32px giữa nhóm.
- Hành động nguy hiểm (xoá, huỷ gói, thanh toán) PHẢI tách khỏi hành động thường dùng.

### 3.3 Lưới và căn lề
- Dùng lưới **12 cột trên desktop, 8 cột trên tablet, 4 cột trên mobile**.
- Gutter (khoảng giữa cột): 16px trên mobile, 24px trên desktop.
- Lề ngoài trang: 16px mobile, 24px tablet, 32–48px desktop.
- Chiều rộng tối đa của nội dung: 1200–1280px, căn giữa.
- Các phần tử cùng cấp PHẢI căn thẳng cùng một cạnh.
- Dùng CSS Grid hoặc Flexbox. KHÔNG ĐƯỢC căn bằng margin thủ công kiểu "đẩy cho vừa mắt".

### 3.3b Mẫu bố cục theo loại trang
| Loại trang | Mẫu quét mắt | Cách bố trí |
|---|---|---|
| Landing page, trang ít chữ | Chữ Z | Logo trên trái → menu và CTA phụ trên phải → hình/video chính ở giữa → CTA chính ở dưới phải |
| Trang nhiều chữ (blog, tài liệu, tin tức) | Chữ F | Tiêu đề rõ, đặt từ khoá ở đầu dòng, subheading thường xuyên, đoạn văn ngắn |
| Dashboard, công cụ | Lưới thẻ | Chỉ số quan trọng nhất ở trên cùng, bộ lọc ở trên, chi tiết bên dưới |

Đây là mô hình gợi ý. Phân cấp thị giác quan trọng hơn việc ép bố cục vào hình chữ Z hay F.

### 3.4 Đối xứng
- Nền bố cục NÊN đối xứng để cân bằng.
- CÓ THỂ dùng bất đối xứng cho điểm nhấn (hình lớn lệch một bên, tiêu đề lệch). KHÔNG ĐƯỢC bất đối xứng toàn trang.

### 3.5 Tương phản làm điểm nhấn
- Dùng tương phản (màu, cỡ, độ đậm) để nhấn mạnh CTA và nội dung quan trọng.
- Hành động nguy hiểm dùng màu cảnh báo (đỏ), hành động an toàn thay thế dùng màu trung tính (xám).
- Nếu mọi phần tử đều nổi bật thì không phần tử nào nổi bật. Giới hạn số điểm nhấn.

---

## 4. DESIGN TOKENS MẶC ĐỊNH

Khi dự án chưa có design system, PHẢI dùng bộ token dưới đây. Mọi giá trị trong giao diện PHẢI lấy từ token, KHÔNG ĐƯỢC dùng số tuỳ ý.

### 4.1 Khoảng cách (hệ 8-point)
```css
:root {
  --space-1: 4px;   /* chỉ dùng cho chi tiết rất nhỏ */
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-5: 24px;
  --space-6: 32px;
  --space-7: 48px;
  --space-8: 64px;
  --space-9: 96px;
}
```
Quy tắc:
- Padding trong component: tối thiểu `--space-4` (16px), trừ component rất nhỏ (badge, chip).
- Khoảng cách giữa các section lớn: `--space-7` đến `--space-9`.
- Khi phân vân giữa hai mức khoảng cách, chọn mức **lớn hơn**.

### 4.2 Typography
```css
:root {
  --font-sans: "Inter", "Be Vietnam Pro", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --text-xs: 0.75rem;   /* 12px: chú thích phụ */
  --text-sm: 0.875rem;  /* 14px: nhãn, caption */
  --text-base: 1rem;    /* 16px: nội dung chính */
  --text-lg: 1.125rem;  /* 18px */
  --text-xl: 1.25rem;   /* 20px */
  --text-2xl: 1.5rem;   /* 24px */
  --text-3xl: 1.875rem; /* 30px */
  --text-4xl: 2.25rem;  /* 36px */
  --text-5xl: 3rem;     /* 48px: hero desktop */
  --leading-body: 1.5;
  --leading-heading: 1.2;
}
```
Quy tắc:
- Cỡ chữ nội dung chính PHẢI ≥ 16px.
- Chữ chức năng (caption, nhãn nhỏ) tối thiểu 12px, ưu tiên 14px.
- `line-height` nội dung = **1.5**; tiêu đề = **1.1–1.3**. Dùng số không đơn vị.
- Độ dài dòng của đoạn văn: **45–75 ký tự**. CSS: `max-width: 65ch`.
- Dùng đơn vị `rem`, KHÔNG dùng `px` cho cỡ chữ.
- Tối đa **2 họ font**. Phân cấp bằng độ đậm (400, 500, 600, 700) thay vì thêm font.
- Font PHẢI hỗ trợ đầy đủ tiếng Việt (dấu thanh, dấu mũ). Gợi ý: Inter, Be Vietnam Pro, Roboto, Noto Sans.
- Chữ in hoa chỉ dùng cho nhãn ngắn. KHÔNG ĐƯỢC in hoa cả đoạn văn.
- KHÔNG ĐƯỢC canh giữa đoạn văn dài hơn 3 dòng.
- Chữ PHẢI không vỡ khi người dùng tăng giãn dòng: line-height 1.5, khoảng sau đoạn 2× cỡ chữ, letter-spacing 0.12em, word-spacing 0.16em.
- Tiêu đề lớn trên mobile NÊN dùng `clamp()`:
```css
h1 { font-size: clamp(2rem, 5vw + 1rem, 3rem); }
```

### 4.3 Màu sắc
Cấu trúc bảng màu:
- **Neutral**: 9–11 bậc xám cho nền, viền, chữ.
- **Primary**: một màu thương hiệu, có các bậc sáng và tối.
- **Semantic**: success (xanh lá), warning (vàng/cam), error (đỏ), info (xanh dương).

Mẫu khởi đầu:
```css
:root {
  --color-bg: #ffffff;
  --color-surface: #f8fafc;
  --color-border: #e2e8f0;
  --color-text: #0f172a;
  --color-text-muted: #475569;
  --color-primary: #2563eb;
  --color-primary-hover: #1d4ed8;
  --color-on-primary: #ffffff;
  --color-success: #15803d;
  --color-warning: #b45309;
  --color-error: #b91c1c;
  --color-info: #0369a1;
}
```
Quy tắc:
- Áp dụng **60-30-10**: 60% màu chủ đạo (nền, bề mặt lớn), 30% màu phụ (card, sidebar, navigation), 10% màu nhấn (CTA).
- Màu primary dùng cho hành động chính. KHÔNG ĐƯỢC dùng cùng màu đó để trang trí.
- KHÔNG ĐƯỢC dùng màu là tín hiệu duy nhất. Trạng thái lỗi PHẢI có icon hoặc chữ đi kèm.
- Màu PHẢI định nghĩa bằng token. KHÔNG ĐƯỢC viết mã màu trực tiếp trong component.
- Dark mode, nếu có: dùng token riêng, giảm độ bão hoà, KHÔNG dùng trắng tinh `#fff` trên đen `#000`, phân lớp nền bằng độ sáng khác nhau thay vì bóng đổ.

### 4.4 Tương phản (bắt buộc)
| Đối tượng | Tỉ lệ tối thiểu |
|---|---|
| Chữ thường (dưới 24px, hoặc dưới 18.66px đậm) | **4.5:1** |
| Chữ lớn | **3:1** |
| Viền input, icon, thành phần giao diện | **3:1** |
| Chữ đặt trên ảnh | Thêm lớp phủ (overlay) để đạt 4.5:1 |

### 4.5 Bo góc, bóng, chuyển động
```css
:root {
  --radius-sm: 4px;
  --radius-md: 8px;
  --radius-lg: 12px;
  --radius-full: 9999px;
  --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.06);
  --shadow-md: 0 4px 12px rgba(15, 23, 42, 0.10);
  --duration-fast: 150ms;
  --duration-base: 250ms;
  --ease-out: cubic-bezier(0.16, 1, 0.3, 1);
}
```
- Dùng **một** mức bo góc chủ đạo cho toàn site (ví dụ `--radius-md`).
- Bóng đổ nhẹ, dùng để thể hiện độ nổi, KHÔNG dùng để trang trí.

---

## 5. ĐIỀU HƯỚNG VÀ KIẾN TRÚC THÔNG TIN

- Menu chính PHẢI đặt ở vị trí dễ thấy (đầu trang hoặc bên trái) và nhất quán giữa mọi trang.
- Menu chính NÊN có **5–7 mục**. Nhiều hơn thì nhóm lại hoặc dùng menu có phân nhóm.
- Nhãn menu PHẢI dùng từ ngữ của người dùng (ví dụ "Bảng giá", "Tính năng"), KHÔNG dùng tên nội bộ hoặc từ mơ hồ.
- Trang hiện tại PHẢI được đánh dấu rõ trong menu (trạng thái active, `aria-current="page"`).
- Site có nhiều tầng PHẢI có **breadcrumb**.
- Mọi trang PHẢI cho người dùng biết "tôi đang ở đâu".
- Ô tìm kiếm đặt ở header với site có nhiều nội dung. Trạng thái "không có kết quả" PHẢI gợi ý hành động tiếp theo.
- Logo PHẢI bấm được và dẫn về trang chủ.
- Footer PHẢI có liên hệ, chính sách, và liên kết phụ quan trọng.
- Mobile: menu thu gọn thành nút menu (hamburger) có nhãn truy cập rõ; hành động chính NÊN nằm trong vùng ngón cái.
- Không có cách cụ thể nào để đếm "số lần bấm tối đa" quan trọng bằng việc mỗi bước rõ ràng và có tín hiệu tiến triển.

---

## 6. CÁC ĐỊNH LUẬT UX VÀ CÁCH ÁP DỤNG

| Định luật | Quy tắc áp dụng cụ thể |
|---|---|
| **Jakob** | Dùng mẫu giao diện quen thuộc, không phát minh lại điều hướng, icon hoặc form chuẩn. |
| **Fitts** | CTA chính PHẢI lớn và gần tầm tay. Đích chạm ≥ 44×44px trên mobile. |
| **Hick** | Giảm số lựa chọn trên mỗi màn hình. Có gợi ý "khuyến nghị" khi có nhiều lựa chọn. Nhóm lựa chọn thành danh mục. |
| **Miller** | Chia thông tin thành nhóm nhỏ. KHÔNG bắt người dùng nhớ thông tin giữa các bước. |
| **Doherty** | Phản hồi trong 400ms. Quá 400ms thì hiện chỉ báo đang xử lý. |
| **Tesler** | Để hệ thống gánh độ phức tạp: giá trị mặc định thông minh, tự điền, tự định dạng. |
| **Postel** | Nhận nhiều định dạng nhập (số điện thoại có hoặc không có dấu cách), chuẩn hoá ở phía sau. |
| **Von Restorff** | Phần tử khác biệt thì được nhớ. Chỉ làm khác biệt phần tử quan trọng nhất. |
| **Goal-Gradient** | Luồng nhiều bước PHẢI có thanh tiến trình hoặc "Bước 2/4". |
| **Peak-End** | Chăm chút màn hình thành công và màn hình kết thúc. |
| **Zeigarnik** | Cho phép lưu nháp và tiếp tục việc dang dở. |
| **Aesthetic-Usability** | Giao diện đẹp được cảm nhận là dễ dùng hơn. Dành thời gian cho độ hoàn thiện, nhưng không thay thế usability. |

---

## 7. 10 USABILITY HEURISTICS: KIỂM TRA CHẤT LƯỢNG

AI PHẢI tự kiểm tra thiết kế theo 10 điểm dưới đây trước khi trả kết quả.

1. **Hiển thị trạng thái hệ thống.** Mọi hành động có phản hồi ngay: nút đổi trạng thái, loading, thông báo đã lưu.
2. **Khớp thế giới thực.** Dùng từ ngữ người dùng quen, không dùng thuật ngữ nội bộ, sắp thông tin theo thứ tự tự nhiên.
3. **Kiểm soát và tự do.** Có Huỷ, Quay lại, Hoàn tác ở mọi thao tác không chắc chắn.
4. **Nhất quán và chuẩn mực.** Cùng một từ cho cùng một hành động. Theo quy ước nền tảng.
5. **Phòng ngừa lỗi.** Ràng buộc đầu vào, giá trị mặc định tốt, xác nhận trước hành động nguy hiểm. Ưu tiên ngăn lỗi tốn kém trước.
6. **Nhận diện thay vì ghi nhớ.** Hiện sẵn tuỳ chọn, đặt trợ giúp đúng ngữ cảnh.
7. **Linh hoạt và hiệu quả.** Có phím tắt hoặc lối tắt cho người dùng thành thạo, người mới vẫn dùng được bình thường.
8. **Thẩm mỹ và tối giản.** Bỏ thông tin thừa. Mỗi thông tin phụ làm giảm độ nổi của thông tin chính.
9. **Giúp khắc phục lỗi.** Thông báo lỗi bằng ngôn ngữ thường, nói rõ vấn đề và cách sửa. KHÔNG dùng mã lỗi trần.
10. **Trợ giúp và tài liệu.** Trợ giúp ngắn gọn, đúng chỗ, nêu các bước cụ thể.

---

## 8. ĐẶC TẢ COMPONENT

### 8.1 Nút (Button)
Cấp độ:
| Cấp | Dùng cho | Kiểu |
|---|---|---|
| Primary | Hành động chính (mỗi vùng chỉ một) | Nền màu primary, chữ trắng |
| Secondary | Hành động phụ | Viền hoặc nền nhạt |
| Tertiary | Hành động ít quan trọng | Chữ, không nền |
| Destructive | Xoá, huỷ không hoàn tác | Nền hoặc viền đỏ |

Quy tắc:
- Nhãn nút PHẢI bắt đầu bằng **động từ + kết quả**: "Tạo tài khoản", "Dùng thử miễn phí", "Tải xuống". KHÔNG ĐƯỢC dùng nhãn mơ hồ như "Submit", "OK", "Gửi" khi có thể nêu rõ hơn.
- Chiều cao tối thiểu: **40px desktop, 44–48px mobile**. Padding ngang tối thiểu 16px.
- Nút PHẢI có đủ trạng thái: default, hover, focus, active, disabled, loading.
- Khi đang xử lý: hiện loading ngay, khoá nút để chống bấm đúp.
- Nút disabled NÊN kèm lời giải thích vì sao đang bị khoá.
- Dùng thẻ `<button>` cho hành động, `<a>` cho điều hướng. KHÔNG ĐƯỢC dùng `<div>` làm nút.
- CTA chính PHẢI nổi bật so với mọi phần tử khác trong vùng.

### 8.2 Form
- Hỏi **chỉ những thông tin thật sự cần**. Bớt trường là cách tăng tỉ lệ hoàn thành hiệu quả nhất.
- Dùng **một cột**. Chỉ đặt hai trường cùng hàng khi chúng liên quan chặt chẽ (ví dụ ngày/tháng/năm, họ/tên).
- Nhãn (label) PHẢI đặt **phía trên** ô nhập và luôn hiển thị. KHÔNG ĐƯỢC dùng placeholder thay label.
- Placeholder chỉ dùng cho ví dụ ngắn: "ví dụ: ten@congty.vn".
- Mỗi ô nhập PHẢI có `<label for>` liên kết đúng.
- Dùng đúng `type` và `inputmode`: `email`, `tel`, `number`, `url`, `password`. Dùng `autocomplete` phù hợp.
- Chiều cao ô nhập tối thiểu 40px desktop, 44–48px mobile. Cỡ chữ trong ô nhập tối thiểu 16px để tránh trình duyệt iOS tự phóng to.
- Validation **inline** và theo thời gian thực: báo lỗi ngay cạnh ô sai, khi người dùng rời ô hoặc sau khi gõ xong. KHÔNG ĐƯỢC gom toàn bộ lỗi lên đầu trang.
- Thông báo lỗi PHẢI nêu **sai gì** và **sửa thế nào**. Ví dụ: "Email chưa đúng định dạng, ví dụ: ten@congty.vn".
- Đánh dấu trường tuỳ chọn là "(không bắt buộc)" nếu đa số trường là bắt buộc.
- Form dài PHẢI chia bước và hiện tiến trình.
- KHÔNG ĐƯỢC chặn dán (paste) vào ô mật khẩu hoặc ô nhập thông thường.
- KHÔNG ĐƯỢC bắt người dùng nhập lại thông tin họ đã cung cấp trong cùng quy trình.
- Nút gửi form PHẢI có nhãn mô tả hành động ("Tạo tài khoản"), không phải "Gửi".

### 8.3 Thẻ (Card)
- Nội dung theo thứ tự: hình/biểu tượng → tiêu đề → mô tả ngắn → hành động.
- Toàn bộ card có thể bấm được thì chỉ dùng **một** liên kết chính, tránh lồng nhiều liên kết.
- Các card trong cùng lưới PHẢI cùng chiều cao hoặc căn nhất quán.

### 8.4 Modal (hộp thoại)
- Chỉ dùng cho tác vụ ngắn cần tập trung hoặc xác nhận.
- PHẢI có cách đóng: nút X, phím Esc, bấm vào nền.
- PHẢI khoá focus bên trong modal khi mở và trả focus về phần tử đã mở nó khi đóng.
- PHẢI có `role="dialog"`, `aria-modal="true"` và tiêu đề có nhãn.
- KHÔNG ĐƯỢC mở modal tự động ngay khi vừa vào trang.

### 8.5 Thông báo (Toast, alert)
- Thông báo thành công: tự ẩn sau 4–6 giây.
- Thông báo lỗi và cảnh báo quan trọng: KHÔNG tự ẩn, có nút đóng.
- Thông báo PHẢI có `role="status"` hoặc `role="alert"` để trình đọc màn hình đọc được.

### 8.6 Tooltip
- Chỉ dùng cho thông tin bổ sung. KHÔNG ĐƯỢC chứa thông tin thiết yếu.
- PHẢI hiện được khi focus bằng bàn phím, không chỉ khi hover.

### 8.7 Bảng dữ liệu
- Số liệu căn phải, chữ căn trái, luôn hiển thị đơn vị.
- Header PHẢI cố định khi cuộn bảng dài.
- Có sắp xếp, lọc, tìm kiếm khi dữ liệu nhiều. Có phân trang hoặc cuộn vô hạn có kiểm soát.
- Mobile: chuyển thành card hoặc cuộn ngang **bên trong container** của bảng. KHÔNG ĐƯỢC để cả trang cuộn ngang.

### 8.7b Tabs, accordion, dropdown
- Tabs PHẢI có `role="tablist"`, điều hướng bằng phím mũi tên.
- Accordion dùng `<button>` có `aria-expanded`.
- Dropdown dùng `<select>` gốc khi có thể. Chỉ tạo dropdown tuỳ biến khi thật cần và phải hỗ trợ đủ bàn phím.

---

## 9. CÁC TRẠNG THÁI BẮT BUỘC CỦA MÀN HÌNH

Mọi màn hình hiển thị dữ liệu PHẢI thiết kế đủ các trạng thái sau:

| Trạng thái | Yêu cầu |
|---|---|
| **Loading** | Dùng skeleton cho danh sách, card, bảng; dùng spinner cho hành động ngắn. Giữ nguyên kích thước để không nhảy bố cục. |
| **Empty** | Giải thích vì sao trống và có nút hành động đầu tiên ("Tạo dự án đầu tiên"). |
| **Error** | Nêu nguyên nhân, cách khắc phục, có nút "Thử lại". |
| **Partial** | Hiển thị phần dữ liệu đã có, báo phần còn thiếu. |
| **Success** | Xác nhận rõ ràng và gợi ý bước tiếp theo. |
| **Offline hoặc quá tải** | Báo rõ và cho phép thử lại sau (nếu áp dụng). |

### Tác vụ chạy lâu (ví dụ tạo ảnh, video, website bằng AI)
- PHẢI hiện tiến trình thật: trạng thái hàng đợi, phần trăm hoặc các bước, thời gian ước tính.
- PHẢI cho phép người dùng rời trang và quay lại mà không mất tác vụ.
- NÊN gửi thông báo khi hoàn thành.
- PHẢI có nút huỷ tác vụ và hiển thị rõ số credit sẽ dùng hoặc đã dùng trước khi bắt đầu.
- Khi thất bại PHẢI nêu lý do và xác nhận credit có bị trừ hay không.

---

## 10. RESPONSIVE VÀ MOBILE-FIRST

- PHẢI thiết kế **mobile-first**: viết CSS cho màn nhỏ trước, mở rộng bằng `min-width`.
- PHẢI có thẻ: `<meta name="viewport" content="width=device-width, initial-scale=1">`.
- Breakpoint tham khảo: 640px, 768px, 1024px, 1280px. Ưu tiên đặt breakpoint theo nội dung bị vỡ.
- PHẢI hiển thị tốt ở chiều rộng **320px** và KHÔNG có cuộn ngang cả trang.
- Đích chạm tối thiểu **44×44px** (khuyến nghị cho mobile); mức tối thiểu tuyệt đối theo chuẩn là 24×24px kèm khoảng cách đủ rộng.
- Khoảng cách giữa hai đích chạm liền kề tối thiểu 8px.
- Hành động chính trên mobile NÊN nằm ở nửa dưới màn hình, trong vùng ngón cái.
- KHÔNG ĐƯỢC giấu chức năng quan trọng trong trạng thái hover (không tồn tại trên cảm ứng).
- Chừa chỗ cho chữ tiếng Việt dài hơn chữ tiếng Anh khoảng 20–30% trong nút và menu.
- Xử lý safe-area (tai thỏ, thanh home) bằng `env(safe-area-inset-*)`.
- Màn hình lớn: giới hạn độ rộng nội dung, KHÔNG ĐƯỢC kéo giãn đoạn văn ra hết màn hình.
- Dashboard trên mobile: chỉ hiện 2–3 chỉ số quan trọng nhất trước, phần còn lại ẩn sau một lần chạm.

---

## 11. ACCESSIBILITY (WCAG 2.2, MỨC AA)

Tất cả mục dưới đây là **PHẢI**.

| Hạng mục | Quy tắc |
|---|---|
| Ngữ nghĩa HTML | Dùng đúng thẻ: `header`, `nav`, `main`, `section`, `footer`, `button`, `a`, `label`, `h1–h6`, `ul/ol`. ARIA chỉ dùng khi HTML thuần không đủ. |
| Văn bản thay thế | Ảnh có ý nghĩa PHẢI có `alt` mô tả. Ảnh trang trí dùng `alt=""`. |
| Tương phản | Theo bảng ở mục 4.4. |
| Bàn phím | Mọi chức năng dùng được bằng bàn phím. Thứ tự Tab theo thứ tự nhìn thấy. Có liên kết "Bỏ qua đến nội dung chính" ở đầu trang. |
| Focus | Mọi phần tử tương tác PHẢI có focus nhìn thấy rõ (viền tối thiểu 2px, tương phản ≥ 3:1). Header hoặc banner dính KHÔNG ĐƯỢC che hoàn toàn phần tử đang focus. KHÔNG ĐƯỢC dùng `outline: none` mà không có kiểu thay thế. |
| Đích chạm | Tối thiểu 24×24px (chuẩn), khuyến nghị 44×44px. |
| Kéo thả | Mọi chức năng kéo thả PHẢI có cách thay thế bằng bấm hoặc bàn phím. |
| Trợ giúp nhất quán | Liên hệ và trợ giúp đặt cùng vị trí trên mọi trang. |
| Nhập lại | KHÔNG bắt nhập lại thông tin đã cung cấp trong cùng quy trình. |
| Xác thực | KHÔNG bắt nhớ, chép, hoặc giải đố để đăng nhập. Cho phép trình quản lý mật khẩu và dán. |
| Reflow | Hiển thị đủ ở 320px rộng, không cuộn ngang. Phóng to chữ 200% không mất nội dung. |
| Màu | KHÔNG dùng màu là tín hiệu duy nhất. |
| Chuyển động | Tôn trọng `prefers-reduced-motion`. KHÔNG nhấp nháy quá 3 lần mỗi giây. |
| Liên kết | Nhãn liên kết có nghĩa riêng ("Xem bảng giá"). KHÔNG dùng "Bấm vào đây". |
| Ngôn ngữ | Khai báo `<html lang="vi">`. |
| Trường form | Mỗi ô nhập có label; lỗi gắn với ô bằng `aria-describedby`; trường lỗi có `aria-invalid="true"`. |

Mẫu CSS tối thiểu:
```css
:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 2px;
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}
```

---

## 12. HIỆU NĂNG

### 12.1 Mục tiêu bắt buộc (Core Web Vitals, đo trên mobile, phân vị 75)
| Chỉ số | Mục tiêu "tốt" |
|---|---|
| LCP (tốc độ hiện nội dung chính) | **≤ 2.5 giây** |
| INP (độ phản hồi tương tác) | **≤ 200 ms** |
| CLS (độ ổn định bố cục) | **≤ 0.1** |

Ngoài ra: trang NÊN hiển thị nội dung chính trong khoảng 3 giây trên mạng di động bình thường.

### 12.2 Quy tắc kỹ thuật
**Ảnh**
- Dùng định dạng hiện đại (WebP hoặc AVIF), có phương án dự phòng khi cần.
- Dùng `srcset` và `sizes` để tải đúng kích thước.
- Ảnh dưới màn hình đầu dùng `loading="lazy"`. Ảnh LCP (ảnh hero) KHÔNG lazy-load, thêm `fetchpriority="high"`.
- PHẢI đặt `width` và `height` hoặc `aspect-ratio` để tránh nhảy bố cục.

**Font**
- Chỉ tải các độ đậm thực sự dùng.
- Dùng `font-display: swap`.
- Cắt tập ký tự (subset) và bao gồm tiếng Việt.
- Preload font chính.

**JavaScript và CSS**
- Tách bundle theo route; trì hoãn (`defer`) script không thiết yếu.
- Hạn chế thư viện nặng và hiệu ứng JS nặng.
- Loại bỏ CSS và JS không dùng.

**Mạng**
- Dùng CDN, nén gzip hoặc brotli, đặt cache hợp lý.

**Cảm nhận tốc độ**
- Dùng skeleton thay cho màn hình trắng.
- Dùng giao diện lạc quan (optimistic UI) cho thao tác đơn giản.

**Chuyển động**
- Chỉ animate `transform` và `opacity`. KHÔNG animate `width`, `height`, `top`, `left`.

---

## 13. HÌNH ẢNH, VIDEO VÀ CHUYỂN ĐỘNG

- Hình ảnh và video PHẢI rõ nét, liên quan đến nội dung, và nhất quán về phong cách (tông màu, góc nhìn, độ bo).
- Đặt chữ trên ảnh thì PHẢI có lớp phủ để đạt tương phản 4.5:1.
- Video nền: tắt tiếng, có nút tạm dừng, có ảnh poster, KHÔNG tự phát trên mobile.
- Video có tiếng KHÔNG ĐƯỢC tự phát.
- Icon dùng một bộ nhất quán (cùng độ dày nét, cùng phong cách). Icon đứng một mình PHẢI có nhãn truy cập (`aria-label`).

### Chuyển động
- Chuyển động chỉ dùng để: giải thích thay đổi, phản hồi, hướng sự chú ý. KHÔNG dùng để trang trí.
- Micro-interaction: 100–200ms. Chuyển cảnh: 200–400ms.
- `ease-out` cho phần tử đi vào, `ease-in` cho phần tử đi ra.
- KHÔNG ĐƯỢC dùng hiệu ứng làm chậm hoặc chặn người dùng thao tác.

---

## 14. NGÔN NGỮ GIAO DIỆN (MICROCOPY)

- Dùng từ ngữ ngắn gọn, dễ hiểu, phù hợp đối tượng. KHÔNG dùng thuật ngữ chuyên ngành nếu không cần.
- Xưng hô nhất quán toàn site (ví dụ luôn dùng "bạn").
- Nút bắt đầu bằng động từ (xem 8.1).
- Thông báo lỗi: nêu vấn đề + cách sửa, giọng trung tính, KHÔNG đổ lỗi người dùng.
  - Sai: "Bạn đã nhập sai."
  - Đúng: "Mật khẩu cần ít nhất 8 ký tự."
- Gợi ý đặt ngay dưới ô nhập ("Ít nhất 8 ký tự"), trước khi người dùng mắc lỗi.
- Empty state: giải thích + hành động ("Chưa có video nào. Tạo video đầu tiên của bạn").
- Xác nhận hành động nguy hiểm nêu rõ hậu quả: "Xoá dự án 'Banner Tết'? Hành động này không thể hoàn tác."
- Tiêu đề trang và mô tả (meta) PHẢI tóm tắt đúng nội dung, có từ khoá chính, mỗi trang là duy nhất.

---

## 15. CHECKLIST TRƯỚC KHI TRẢ KẾT QUẢ

AI PHẢI duyệt toàn bộ danh sách này. Mục nào không đạt thì sửa trước khi giao.

### Mục tiêu và nội dung
- [ ] Trang có đúng một mục tiêu và một CTA chính.
- [ ] Có đúng một `h1`; thứ tự heading tuần tự.
- [ ] Nội dung thật, không lorem ipsum.
- [ ] Từ ngữ đơn giản, nhất quán.

### Thị giác
- [ ] Phân cấp rõ: nhìn lướt 5 giây vẫn thấy đâu là chính.
- [ ] Mọi khoảng cách, màu, cỡ chữ, bo góc lấy từ token.
- [ ] Không quá 2 họ font; chữ chính ≥ 16px; line-height ~1.5; dòng ≤ 75 ký tự.
- [ ] Màu theo 60-30-10; tương phản đạt 4.5:1 và 3:1.

### Tương tác
- [ ] Nút và liên kết có đủ trạng thái hover, focus, active, disabled, loading.
- [ ] Màn hình dữ liệu có đủ loading, empty, error, success.
- [ ] Form một cột, label phía trên, validation inline, lỗi nói rõ cách sửa.
- [ ] Hành động nguy hiểm có xác nhận hoặc hoàn tác.
- [ ] Mọi thao tác có phản hồi trong 400ms hoặc có chỉ báo tiến trình.

### Responsive và accessibility
- [ ] Hiển thị đúng ở 320px, 768px, 1024px, 1280px; không cuộn ngang cả trang.
- [ ] Đích chạm ≥ 44px trên mobile (tối thiểu tuyệt đối 24px).
- [ ] Toàn bộ chức năng dùng được bằng bàn phím; focus nhìn thấy, không bị che.
- [ ] Ảnh có `alt`; có `lang="vi"`; dùng HTML ngữ nghĩa.
- [ ] Có xử lý `prefers-reduced-motion`.

### Hiệu năng
- [ ] Ảnh tối ưu, có kích thước khai báo; ảnh hero không lazy-load.
- [ ] Font đã subset có tiếng Việt, dùng `font-display: swap`.
- [ ] Không có animation trên thuộc tính gây reflow.
- [ ] Mục tiêu LCP ≤ 2.5s, INP ≤ 200ms, CLS ≤ 0.1.

### Cuối cùng
- [ ] Đã nêu rõ mọi giả định đã đặt ra trong một vài dòng ngắn.

---

## 16. LỖI CẦN TRÁNH (ANTI-PATTERNS)

| KHÔNG ĐƯỢC làm | Làm thay thế |
|---|---|
| Dùng nhiều font, nhiều màu, nhiều hiệu ứng | 1–2 font, bảng màu giới hạn, chuyển động có mục đích |
| Nhiều CTA ngang hàng nhau | Một CTA chính mỗi vùng |
| Chữ xám nhạt trên nền trắng | Đạt tương phản 4.5:1 |
| Placeholder thay cho label | Label luôn hiển thị phía trên ô nhập |
| Chỉ dùng màu đỏ để báo lỗi | Thêm icon và chữ giải thích |
| Slider tự chạy chứa nhiều thông tin quan trọng | Một hero rõ ràng, hoặc để người dùng tự điều khiển |
| Popup chặn ngay khi vừa vào trang | Hiện theo hành vi người dùng, dễ đóng |
| Ảnh và video nặng chưa tối ưu | Nén, lazy-load, CDN |
| Menu mơ hồ, quá sâu | Từ ngữ người dùng, kiến trúc rõ ràng, có breadcrumb |
| Bố cục dịch chuyển khi tải | Khai báo kích thước ảnh, khung quảng cáo, iframe trước |
| Thông báo lỗi chung chung ("Đã có lỗi") | Nêu nguyên nhân và cách sửa |
| Bỏ qua trạng thái empty, loading, error | Thiết kế đủ mọi trạng thái |
| Chức năng quan trọng chỉ có khi hover | Có phương án chạm và bàn phím |
| Dùng `div` làm nút, `outline: none` | Dùng `button`, giữ focus nhìn thấy |
| Mẫu gây hiểu lầm (ẩn nút huỷ, đếm ngược giả, tick sẵn đăng ký) | Thiết kế trung thực, dễ huỷ, dễ rút lui |
| Chặn dán vào ô mật khẩu | Cho phép dán và trình quản lý mật khẩu |
| Căn giữa đoạn văn dài | Căn trái đoạn văn dài |

---

## 17. TIÊU CHÍ ĐÁNH GIÁ CHẤT LƯỢNG ĐẦU RA

Một giao diện đạt yêu cầu khi thoả mãn **tất cả** điều sau:
1. Người dùng mới nhìn 5 giây hiểu được trang dùng để làm gì và hành động chính là gì.
2. Người dùng hoàn thành tác vụ chính mà không cần hướng dẫn.
3. Giao diện không vỡ ở 320px, 768px, 1280px.
4. Dùng được hoàn toàn bằng bàn phím.
5. Đạt tương phản AA.
6. Đạt mục tiêu Core Web Vitals.
7. Mọi giá trị giao diện lấy từ token; mọi component có đủ trạng thái.

---

## 18. TÀI LIỆU THAM KHẢO

- Nielsen Norman Group: 10 Usability Heuristics. https://www.nngroup.com/articles/ten-usability-heuristics/
- Laws of UX. https://lawsofux.com/
- W3C: WCAG 2.2. https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/
- web.dev: Core Web Vitals. https://web.dev/articles/defining-core-web-vitals-thresholds
- Baymard Institute: Form design. https://baymard.com/learn/form-design
- Figma: UI design principles. https://www.figma.com/resource-library/ui-design-principles/
- Zozo: 20 nguyên tắc thiết kế website. https://zozo.vn/blog/20-nguyen-tac-thiet-ke-website-chuyen-nghiep-735
- P.A Việt Nam: 10 nguyên tắc thiết kế trang web. https://www.pavietnam.vn/vn/tin-tuc-nguyen-tac-thiet-ke-trang-web-chuyen-nghiep-than-thien-nguoi-dung.html
