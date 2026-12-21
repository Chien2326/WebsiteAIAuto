-- News and guides shown on /news, written by admins.
-- body is plain text: blank lines separate paragraphs, "## " starts a heading
-- and "- " starts a list item. It is rendered as text, never as HTML.
CREATE TABLE posts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(120) NOT NULL,
    title VARCHAR(200) NOT NULL,
    excerpt VARCHAR(400) NOT NULL DEFAULT '',
    body TEXT NOT NULL,
    category VARCHAR(20) NOT NULL DEFAULT 'news',
    status VARCHAR(20) NOT NULL DEFAULT 'draft',
    published_at TIMESTAMPTZ,
    author_id UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT posts_slug_unique UNIQUE (slug),
    CONSTRAINT posts_slug_format CHECK (slug ~ '^[a-z0-9]([a-z0-9-]{0,118}[a-z0-9])?$'),
    CONSTRAINT posts_title_not_blank CHECK (btrim(title) <> ''),
    CONSTRAINT posts_body_not_blank CHECK (btrim(body) <> ''),
    CONSTRAINT posts_category_valid CHECK (category IN ('news', 'guide', 'update')),
    CONSTRAINT posts_status_valid CHECK (status IN ('draft', 'published')),
    CONSTRAINT posts_published_has_time CHECK (status <> 'published' OR published_at IS NOT NULL)
);

CREATE INDEX idx_posts_published
    ON posts (published_at DESC)
    WHERE status = 'published';

CREATE TRIGGER trg_posts_updated_at
    BEFORE UPDATE ON posts
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Starter articles. Admins can edit or delete them under /admin/posts.
INSERT INTO posts (slug, title, excerpt, body, category, status, published_at) VALUES
(
    'chao-mung-den-voi-c9studio',
    'Chào mừng đến với C9Studio',
    'Một nơi để biến ý tưởng thành hình ảnh, video và website chỉ bằng một câu mô tả. Đây là những gì bạn có thể làm ngay hôm nay.',
    'C9Studio ra đời với một mục tiêu đơn giản: ai cũng có thể tạo ra nội dung đẹp mà không cần biết thiết kế, dựng phim hay lập trình. Bạn chỉ cần mô tả điều mình muốn, phần còn lại để AI lo.

## Ba công cụ trong một tài khoản
- Tạo ảnh: chọn phong cách, tỷ lệ khung hình và tạo tối đa 4 ảnh mỗi lần.
- Tạo video: video ngắn 5 hoặc 10 giây từ một đoạn mô tả cảnh quay.
- Tạo website: AI viết nội dung cho một trang web hoàn chỉnh, bạn chỉnh sửa rồi xuất bản với đường dẫn riêng hoặc tải về.

## Bắt đầu miễn phí
Mỗi tài khoản mới nhận 10 credit để dùng thử tất cả công cụ. Việc đăng ký chỉ mất chưa đầy một phút và không cần thẻ thanh toán.

## Mọi thứ được lưu lại
Mọi ảnh, video và website bạn tạo đều nằm trong Thư viện. Bạn có thể xem lại, tải về hoặc dùng lại cài đặt cũ để tạo phiên bản mới bất cứ lúc nào.

Chúc bạn sáng tạo vui vẻ!',
    'update',
    'published',
    CURRENT_TIMESTAMP - interval '4 days'
),
(
    'bi-quyet-viet-prompt-tao-anh',
    'Bí quyết viết prompt để AI tạo ảnh đúng ý',
    'Prompt càng cụ thể, ảnh càng đúng ý. Năm yếu tố giúp mô tả của bạn rõ ràng hơn, kèm ví dụ trước và sau.',
    'AI không đọc được suy nghĩ của bạn, nó chỉ đọc những gì bạn viết. Một prompt tốt thường trả lời đủ năm câu hỏi dưới đây.

## 1. Chủ thể là gì?
Nói rõ đối tượng chính: "một chú mèo lông cam" tốt hơn "con mèo".

## 2. Ở đâu, lúc nào?
Bối cảnh và thời điểm quyết định không khí của bức ảnh: "trên bậu cửa sổ gỗ, buổi sáng sớm".

## 3. Ánh sáng thế nào?
- Ánh sáng hoàng hôn cho cảm giác ấm áp.
- Ánh sáng xanh của đèn neon cho cảm giác hiện đại, đô thị.
- Ánh sáng tự nhiên dịu nhẹ phù hợp ảnh chân dung.

## 4. Phong cách
Hãy chọn phong cách (Điện ảnh, Minh họa, Tả thực, 3D) ngay trong công cụ, rồi bổ sung chi tiết như "màu phim cổ điển" hoặc "nét vẽ màu nước".

## 5. Bố cục
"Cận cảnh", "toàn cảnh", "nhìn từ trên cao" giúp AI sắp xếp khung hình. Kết hợp với tỷ lệ 16:9 cho ảnh ngang hoặc 9:16 cho ảnh dọc điện thoại.

## Ví dụ
Trước: "con mèo".

Sau: "Một chú mèo lông cam nằm cuộn tròn trên bậu cửa sổ gỗ, nắng sớm chiếu qua rèm voan, cận cảnh, màu phim ấm, chi tiết lông mềm mại".

## Mẹo nhỏ
- Tạo 2–4 ảnh cùng lúc để có nhiều lựa chọn.
- Dùng nút "Tạo lại" trong Thư viện để thử biến thể với cùng cài đặt.
- Tránh nhồi quá nhiều ý trái ngược nhau vào một prompt.',
    'guide',
    'published',
    CURRENT_TIMESTAMP - interval '3 days'
),
(
    'meo-tao-video-ngan-an-tuong',
    'Mẹo tạo video ngắn ấn tượng bằng AI',
    'Video AI đẹp nhất khi bạn mô tả như một đạo diễn: một cảnh, một chuyển động máy quay, một cảm xúc.',
    'Video ngắn chỉ có 5 hoặc 10 giây, vì vậy hãy tập trung vào một khoảnh khắc thay vì cả một câu chuyện dài.

## Một cảnh duy nhất
Mô tả một khung cảnh rõ ràng: "con phố cổ sau cơn mưa, đèn lồng phản chiếu trên mặt đường".

## Nói cách máy quay di chuyển
- "Máy quay lướt chậm về phía trước"
- "Máy quay bay từ trên cao xuống"
- "Máy quay đứng yên, sóng biển vỗ vào bờ"

## Chọn thời lượng hợp lý
Video 5 giây phù hợp để thử ý tưởng và tiết kiệm credit. Khi đã ưng ý với mô tả, hãy chuyển sang 10 giây.

## Chọn tỷ lệ theo nơi đăng
- 16:9 cho YouTube và màn hình máy tính.
- 9:16 cho TikTok, Reels, Shorts.
- 1:1 cho bài đăng mạng xã hội dạng vuông.

## Kiên nhẫn một chút
Video mất nhiều thời gian hơn ảnh. Bạn có thể rời trang trong lúc chờ, video sẽ được lưu trong Thư viện khi hoàn tất.',
    'guide',
    'published',
    CURRENT_TIMESTAMP - interval '2 days'
),
(
    'huong-dan-tao-website-trong-5-phut',
    'Hướng dẫn tạo và xuất bản website trong 5 phút',
    'Từ một đoạn mô tả đến một trang web có đường dẫn riêng: ba bước Tạo bằng AI, Chỉnh sửa và Xuất bản.',
    'Trình tạo website của C9Studio giúp bạn có ngay một trang giới thiệu cho cửa hàng, nhà hàng, studio hay portfolio cá nhân.

## Bước 1: Tạo bằng AI
Mô tả doanh nghiệp hoặc dự án của bạn: bạn làm gì, cho ai, điều gì khiến bạn khác biệt. Chọn loại website, bảng màu, ngôn ngữ và có thể bật "Tạo ảnh hero bằng AI".

AI sẽ viết nội dung cho các phần: mở đầu, giới thiệu, dịch vụ, quy trình, câu hỏi thường gặp và liên hệ.

## Bước 2: Chỉnh sửa
- Sửa bất kỳ nội dung nào, bản xem trước cập nhật ngay.
- Ẩn, hiện hoặc đổi thứ tự các phần.
- Chọn một ảnh bạn đã tạo trong Thư viện làm ảnh hero.
- Tự nhập email, số điện thoại, địa chỉ ở phần Liên hệ. AI không tự bịa thông tin liên hệ.

## Bước 3: Lưu và xuất bản
Đặt tên và đường dẫn cho website rồi bấm Xuất bản. Trang của bạn sẽ có địa chỉ riêng mà ai cũng truy cập được. Mỗi lần lưu tạo một phiên bản mới, và bạn có thể gỡ xuất bản bất cứ lúc nào.

## Muốn tự lưu trữ?
Bấm "Tải về (.zip)" để nhận mã HTML/CSS của website và đưa lên bất kỳ dịch vụ lưu trữ nào.',
    'guide',
    'published',
    CURRENT_TIMESTAMP - interval '1 day'
),
(
    'credit-hoat-dong-nhu-the-nao',
    'Credit hoạt động như thế nào?',
    'Trả theo mức dùng, không thuê bao: credit được trừ khi bắt đầu tạo và tự hoàn lại nếu tạo không thành công.',
    'C9Studio dùng credit thay cho gói thuê bao. Bạn chỉ trả cho những gì mình thực sự tạo ra.

## Mỗi công cụ tốn bao nhiêu?
Mức giá hiện tại luôn được hiển thị trên nút tạo và trên trang Bảng giá. Tạo ảnh tính theo số ảnh, tạo video tính theo số giây, tạo website tính theo mỗi lần tạo (cộng thêm nếu bạn bật ảnh hero).

## Khi nào credit được hoàn lại?
- Khi AI gặp lỗi và không tạo được nội dung: hoàn toàn bộ.
- Khi bạn yêu cầu nhiều ảnh nhưng chỉ một phần được tạo: hoàn phần còn thiếu.
- Khi yêu cầu bị gián đoạn, ví dụ máy chủ khởi động lại: hệ thống tự hoàn sau ít phút.

## Mua thêm credit
Chọn gói trên trang Bảng giá và thanh toán bằng phương thức bạn thích. Credit được cộng ngay khi cổng thanh toán xác nhận, không hết hạn và không tự gia hạn.

## Theo dõi minh bạch
Trang "Credit & thanh toán" ghi lại từng lần cộng và trừ credit, cùng toàn bộ giao dịch mua của bạn.',
    'guide',
    'published',
    CURRENT_TIMESTAMP
);
