import { Fragment, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "./api.js";
import { useAuth } from "./auth-context.js";

const SITE_NAME = "C9Studio";
const LEGAL_UPDATED = "13/11/2026";
const CATEGORY_LABELS = { news: "Tin tức", guide: "Hướng dẫn", update: "Cập nhật" };

export function useTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} · ${SITE_NAME}` : `${SITE_NAME} · Tạo ảnh, video và website bằng AI`;
  }, [title]);
}

const formatDate = (value) =>
  value ? new Date(value).toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" }) : "";

/** Renders a post body: blank lines split blocks, "## " headings, "- " list items. Text only. */
export function PostBody({ body }) {
  const blocks = [];
  let list = null;
  let paragraph = [];
  const flushParagraph = () => {
    if (paragraph.length) blocks.push({ type: "p", lines: paragraph });
    paragraph = [];
  };
  const flushList = () => {
    if (list) blocks.push({ type: "ul", items: list });
    list = null;
  };
  for (const raw of body.split(/\r?\n/)) {
    const line = raw.trimEnd();
    if (!line.trim()) {
      flushParagraph();
      flushList();
    } else if (line.startsWith("## ")) {
      flushParagraph();
      flushList();
      blocks.push({ type: "h2", text: line.slice(3) });
    } else if (line.startsWith("- ")) {
      flushParagraph();
      (list ||= []).push(line.slice(2));
    } else {
      flushList();
      paragraph.push(line);
    }
  }
  flushParagraph();
  flushList();
  return <div className="post-body">
    {blocks.map((block, index) => {
      if (block.type === "h2") return <h2 key={index}>{block.text}</h2>;
      if (block.type === "ul") return <ul key={index}>{block.items.map((item, i) => <li key={i}>{item}</li>)}</ul>;
      return <p key={index}>{block.lines.map((line, i) => <Fragment key={i}>{i > 0 && <br />}{line}</Fragment>)}</p>;
    })}
  </div>;
}

function PostCard({ post, featured = false }) {
  const hasCover = Boolean(post.cover_image_url);
  return <article className="post-card">
    <Link to={`/news/${post.slug}`} className={`post-card-link${featured ? " is-featured" : ""}${featured && !hasCover ? " is-text-only" : ""}`}>
      {hasCover
        ? <img className="post-cover-image" src={post.cover_image_url} alt={`Ảnh bìa: ${post.title}`} loading="lazy" />
        : !featured && <span className="post-cover-fallback" aria-hidden="true"><span>C9Studio</span><small>{CATEGORY_LABELS[post.category] || "Tin tức"}</small></span>}
      <span className="post-card-content">
      <span className={`post-category category-${post.category}`}>{CATEGORY_LABELS[post.category]}</span>
      <h3>{post.title}</h3>
      <p>{post.excerpt}</p>
      <span className="post-meta">{formatDate(post.published_at)} · {post.reading_minutes} phút đọc</span>
      </span>
    </Link>
  </article>;
}

function SectionHeading({ eyebrow, title, children }) {
  return <div className="section-heading">
    <span className="section-eyebrow">{eyebrow}</span>
    <h2>{title}</h2>
    {children && <p>{children}</p>}
  </div>;
}

const TOOLS = [
  {
    icon: "🎨", tone: "image", title: "Tạo hình ảnh", path: "/image",
    text: "Mô tả bằng tiếng Việt, nhận về ảnh chất lượng cao để đăng mạng xã hội, làm banner hay minh họa bài viết.",
    points: ["4 phong cách: Điện ảnh, Minh họa, Tả thực, 3D", "Tỷ lệ vuông, ngang 16:9 hoặc dọc 9:16", "Tạo tối đa 4 ảnh mỗi lần để chọn"],
  },
  {
    icon: "🎬", tone: "video", title: "Tạo video", path: "/video",
    text: "Biến một đoạn mô tả cảnh quay thành video ngắn cho TikTok, Reels, YouTube Shorts hoặc trình chiếu.",
    points: ["Video 5 hoặc 10 giây", "Điện ảnh, Tả thực, Hoạt hình, 3D", "Tỷ lệ phù hợp mọi nền tảng"],
  },
  {
    icon: "🌐", tone: "website", title: "Tạo website", path: "/website",
    text: "AI viết toàn bộ nội dung trang giới thiệu, bạn chỉnh sửa trực quan rồi xuất bản chỉ với một cú nhấp.",
    points: ["6 phần nội dung, ảnh hero do AI tạo", "Chỉnh sửa, đổi màu, đổi bố cục", "Xuất bản đường dẫn riêng hoặc tải mã nguồn"],
  },
];

const BENEFITS = [
  ["↺", "Credit minh bạch", "Chỉ trừ khi tạo, tự hoàn lại khi AI gặp lỗi. Mọi biến động đều có trong lịch sử."],
  ["🗂", "Thư viện lưu trữ", "Mọi ảnh, video và website đều được lưu lại để xem, tải về hoặc tạo lại."],
  ["⏱", "Không phải chờ trên trang", "Yêu cầu chạy nền, bạn có thể rời trang và quay lại khi hoàn tất."],
  ["₫", "Thanh toán quen thuộc", "Mua credit bằng các phương thức thanh toán phổ biến tại Việt Nam, không thuê bao."],
  ["G", "Đăng nhập nhanh", "Đăng ký bằng email và mật khẩu chỉ trong vài giây."],
  ["🔒", "Bảo mật dữ liệu", "Kết quả của bạn chỉ bạn xem được, trừ khi bạn chủ động xuất bản website."],
];

// Shown instead of the social sign-in benefit when social sign-in is off.
const IDEAS_BENEFIT = ["💡", "Gợi ý sẵn có", "Mỗi công cụ có ý tưởng mẫu và gợi ý prompt để bạn bắt đầu ngay."];

const HOME_FAQ = [
  ["Tôi có cần biết thiết kế hay lập trình không?", "Không. Bạn chỉ cần mô tả điều mình muốn bằng tiếng Việt hoặc tiếng Anh; mọi công cụ đều có gợi ý để bắt đầu."],
  ["Dùng thử có mất phí không?", "Không. Tài khoản mới nhận 10 credit miễn phí để thử tất cả công cụ, không cần thẻ thanh toán."],
  ["Nếu AI tạo lỗi thì credit có bị mất không?", "Không. Credit được hoàn tự động khi việc tạo không thành công, kể cả khi chỉ một phần ảnh bị lỗi."],
  ["Website tạo ra có thuộc về tôi không?", "Có. Bạn có thể xuất bản với đường dẫn riêng hoặc tải mã nguồn HTML/CSS về để tự lưu trữ."],
];

export function HomePage() {
  useTitle("");
  const { user, config } = useAuth();
  const [posts, setPosts] = useState([]);
  const prices = config.credit_prices;
  const startPath = user ? "/dashboard" : "/register";

  useEffect(() => {
    api("/api/posts?limit=3").then((result) => setPosts(result.items)).catch(() => setPosts([]));
  }, []);

  return <main className="marketing">
    <section className="home-hero">
      <div className="home-hero-glow" aria-hidden="true" />
      <span className="badge">NỀN TẢNG SÁNG TẠO BẰNG AI</span>
      <h1>Từ một câu mô tả<br /><span>đến ảnh, video và website.</span></h1>
      <p>C9Studio giúp cá nhân, cửa hàng và doanh nghiệp nhỏ tạo nội dung đẹp trong vài phút, không cần thiết kế, dựng phim hay lập trình.</p>
      <div className="home-hero-actions">
        <Link to={startPath} className="btn primary">{user ? "Vào không gian sáng tạo" : "Bắt đầu miễn phí"}</Link>
        <Link to="/pricing" className="btn secondary">Xem bảng giá</Link>
      </div>
      {!user && <small className="home-hero-note">Nhận 10 credit khi đăng ký · Không cần thẻ thanh toán</small>}
      <div className="home-facts">
        <div><strong>3</strong><span>công cụ AI trong một tài khoản</span></div>
        <div><strong>10</strong><span>credit miễn phí khi đăng ký</span></div>
        <div><strong>2</strong><span>ngôn ngữ cho website: Việt & Anh</span></div>
        <div><strong>0đ</strong><span>phí duy trì hằng tháng</span></div>
      </div>
    </section>

    <section className="home-section" id="cong-cu">
      <SectionHeading eyebrow="CÔNG CỤ" title="Ba công cụ, một quy trình">
        Mọi công cụ dùng chung tài khoản, credit và thư viện của bạn.
      </SectionHeading>
      <div className="tool-showcase">
        {TOOLS.map((tool) => (
          <article key={tool.path} className={`tool-feature tone-${tool.tone}`}>
            <div className="tool-feature-icon" aria-hidden="true">{tool.icon}</div>
            <h3>{tool.title}</h3>
            <p>{tool.text}</p>
            <ul>{tool.points.map((point) => <li key={point}>{point}</li>)}</ul>
            <Link to={user ? tool.path : "/register"} className="tool-feature-link">Thử ngay <span aria-hidden="true">→</span></Link>
          </article>
        ))}
      </div>
    </section>

    <section className="home-section">
      <SectionHeading eyebrow="CÁCH HOẠT ĐỘNG" title="Ba bước là xong" />
      <ol className="steps">
        <li><span>1</span><h3>Mô tả ý tưởng</h3><p>Viết điều bạn muốn, chọn phong cách và tỷ lệ. Có sẵn gợi ý để bắt đầu nhanh.</p></li>
        <li><span>2</span><h3>AI tạo nội dung</h3><p>Yêu cầu chạy nền trên máy chủ. Bạn có thể làm việc khác trong lúc chờ.</p></li>
        <li><span>3</span><h3>Tải về hoặc xuất bản</h3><p>Lưu vào thư viện, tải về thiết bị, hoặc xuất bản website với đường dẫn riêng.</p></li>
      </ol>
    </section>

    <section className="home-section">
      <SectionHeading eyebrow="VÌ SAO CHỌN C9STUDIO" title="Được xây dựng cho người dùng Việt" />
      <div className="benefit-grid">
        {BENEFITS.map((item) => (item[1] === "Đăng nhập nhanh" ? IDEAS_BENEFIT : item)).map(([icon, title, text]) => (
          <article key={title} className="benefit">
            <span className="benefit-icon" aria-hidden="true">{icon}</span>
            <div><h3>{title}</h3><p>{text}</p></div>
          </article>
        ))}
      </div>
    </section>

    {prices && <section className="home-section">
      <SectionHeading eyebrow="GIÁ" title="Trả theo mức dùng, không thuê bao">
        Mua credit một lần, dùng cho mọi công cụ. Credit không hết hạn.
      </SectionHeading>
      <div className="price-strip">
        <div><span>Mỗi ảnh</span><strong>{prices.image_per_image} credit</strong></div>
        <div><span>Mỗi video</span><strong>{prices.video_per_video} credit</strong></div>
        <div><span>Mỗi website</span><strong>{prices.website} credit</strong></div>
        <Link to="/pricing" className="btn primary">Xem các gói credit</Link>
      </div>
    </section>}

    {posts.length > 0 && <section className="home-section">
      <SectionHeading eyebrow="TIN TỨC & HƯỚNG DẪN" title="Mẹo để sáng tạo tốt hơn" />
      <div className="post-grid">{posts.map((post) => <PostCard key={post.id} post={post} />)}</div>
      <div className="section-more"><Link to="/news">Xem tất cả bài viết →</Link></div>
    </section>}

    <section className="home-section">
      <SectionHeading eyebrow="HỎI ĐÁP" title="Câu hỏi thường gặp" />
      <div className="faq-list">
        {HOME_FAQ.map(([question, answer]) => <details key={question}><summary>{question}</summary><p>{answer}</p></details>)}
      </div>
      <div className="section-more"><Link to="/faq">Xem thêm câu hỏi →</Link></div>
    </section>

    <section className="cta-band">
      <h2>Sẵn sàng tạo tác phẩm đầu tiên?</h2>
      <p>Chỉ mất một phút để đăng ký và bắt đầu.</p>
      <Link to={startPath} className="btn primary">{user ? "Mở Dashboard" : "Tạo tài khoản miễn phí"}</Link>
    </section>
  </main>;
}

export function AboutPage() {
  useTitle("Giới thiệu");
  return <main className="marketing">
    <header className="page-hero">
      <span className="section-eyebrow">GIỚI THIỆU</span>
      <h1>Sáng tạo nội dung không còn là việc của riêng chuyên gia</h1>
      <p>C9Studio đưa sức mạnh của trí tuệ nhân tạo vào một giao diện tiếng Việt đơn giản, để ai cũng có thể tạo hình ảnh, video và website cho công việc của mình.</p>
    </header>

    <section className="home-section about-grid">
      <div>
        <h2>Sứ mệnh</h2>
        <p>Rất nhiều cửa hàng nhỏ, người bán hàng online, sinh viên và người làm sáng tạo tự do cần nội dung đẹp mỗi ngày nhưng không có thời gian, ngân sách hay kỹ năng để thuê thiết kế. Chúng tôi muốn rút ngắn khoảng cách đó: từ một ý tưởng trong đầu đến một sản phẩm dùng được ngay, trong vài phút.</p>
      </div>
      <div>
        <h2>Chúng tôi làm gì</h2>
        <ul className="check-list">
          <li>Tạo ảnh minh họa, ảnh sản phẩm, ảnh mạng xã hội từ mô tả bằng lời.</li>
          <li>Tạo video ngắn cho các nền tảng video dọc và ngang.</li>
          <li>Viết nội dung và dựng website giới thiệu có thể xuất bản ngay.</li>
          <li>Lưu trữ mọi kết quả trong thư viện cá nhân.</li>
        </ul>
      </div>
    </section>

    <section className="home-section">
      <SectionHeading eyebrow="NGUYÊN TẮC" title="Những điều chúng tôi cam kết" />
      <div className="benefit-grid">
        <article className="benefit"><span className="benefit-icon" aria-hidden="true">₫</span><div><h3>Công bằng về chi phí</h3><p>Không thuê bao, không phí ẩn. Bạn chỉ trả cho nội dung được tạo thành công.</p></div></article>
        <article className="benefit"><span className="benefit-icon" aria-hidden="true">🔒</span><div><h3>Tôn trọng dữ liệu</h3><p>Kết quả của bạn là riêng tư. Chúng tôi không bán dữ liệu cho bên thứ ba.</p></div></article>
        <article className="benefit"><span className="benefit-icon" aria-hidden="true">✓</span><div><h3>Trung thực</h3><p>AI không tự bịa đánh giá khách hàng hay thông tin liên hệ trên website của bạn.</p></div></article>
      </div>
    </section>

    <section className="home-section about-grid">
      <div>
        <h2>Công nghệ</h2>
        <p>Hệ thống sử dụng các mô hình AI tạo ảnh, video và văn bản thông qua nền tảng Pollinations. Ứng dụng được xây dựng bằng FastAPI và React, dữ liệu lưu trên PostgreSQL. Mọi yêu cầu tạo nội dung được xử lý trên máy chủ; khóa truy cập dịch vụ AI không bao giờ được gửi tới trình duyệt.</p>
      </div>
      <div>
        <h2>Liên hệ</h2>
        <p>Bạn có câu hỏi, góp ý hoặc muốn hợp tác? Chúng tôi luôn sẵn sàng lắng nghe.</p>
        <Link to="/contact" className="btn primary">Gửi lời nhắn</Link>
      </div>
    </section>
  </main>;
}

const FAQ_GROUPS = [
  ["Tài khoản", [
    ["Làm sao để đăng ký?", "Bấm Đăng ký và nhập họ tên, email, mật khẩu."],
    ["Tôi quên mật khẩu thì làm thế nào?", "Bấm \"Quên mật khẩu?\" ở trang Đăng nhập và nhập email đã đăng ký. Bạn sẽ nhận liên kết đặt mật khẩu mới, có hiệu lực trong 1 giờ."],
    ["Vì sao tôi cần xác thực email?", "Xác thực email giúp bảo vệ tài khoản, cho phép khôi phục mật khẩu và ngăn việc tạo nhiều tài khoản để lạm dụng credit miễn phí. Bạn cần xác thực trước khi tạo nội dung, mua credit hoặc xuất bản website."],
    ["Làm sao để xóa tài khoản hoặc tải dữ liệu của tôi?", "Vào trang Tài khoản (bấm vào tên của bạn trên thanh menu). Tại đây bạn có thể tải toàn bộ dữ liệu của mình hoặc xóa vĩnh viễn tài khoản."],
  ]],
  ["Credit & thanh toán", [
    ["Credit là gì?", "Credit là đơn vị dùng cho mọi công cụ. Mức credit cho từng loại nội dung luôn hiển thị trên nút tạo và trên trang Bảng giá."],
    ["Khi nào credit được hoàn lại?", "Khi AI không tạo được nội dung, khi chỉ một phần ảnh được tạo (hoàn phần thiếu), hoặc khi yêu cầu bị gián đoạn. Việc hoàn diễn ra tự động."],
    ["Credit có hết hạn không?", "Không. Credit đã mua không hết hạn và không có phí duy trì."],
    ["Tôi đã thanh toán nhưng chưa thấy credit?", "Credit được cộng ngay khi cổng thanh toán xác nhận, thường trong vài giây. Nếu sau 15 phút vẫn chưa có, hãy gửi mã giao dịch (trong trang Credit & thanh toán) qua trang Liên hệ."],
  ]],
  ["Tạo nội dung", [
    ["Mất bao lâu để tạo xong?", "Ảnh và nội dung website thường mất vài giây đến một phút; video có thể lâu hơn. Bạn có thể rời trang, kết quả sẽ nằm trong Thư viện."],
    ["Tôi có thể dùng nội dung cho mục đích thương mại không?", "Bạn chịu trách nhiệm về cách sử dụng nội dung. Hãy đảm bảo nội dung không vi phạm quyền của người khác và tuân thủ điều khoản của nhà cung cấp mô hình AI. Xem thêm Điều khoản sử dụng."],
    ["Làm sao xóa một kết quả?", "Vào Thư viện và bấm Xóa trên kết quả đó. Tệp sẽ bị xóa vĩnh viễn khỏi máy chủ."],
  ]],
  ["Website", [
    ["Website xuất bản có địa chỉ như thế nào?", "Mỗi website có đường dẫn dạng /s/ten-website/ trên tên miền của C9Studio. Bạn tự chọn phần tên khi lưu."],
    ["Tôi có thể dùng tên miền riêng không?", "Hiện chưa hỗ trợ trực tiếp. Bạn có thể tải mã nguồn (.zip) về và đưa lên dịch vụ lưu trữ gắn với tên miền của bạn."],
    ["Tôi tạo được bao nhiêu website?", "Mỗi tài khoản lưu được tối đa 10 website; mỗi website có nhiều phiên bản."],
  ]],
];

export function FaqPage() {
  useTitle("Câu hỏi thường gặp");
  return <main className="marketing">
    <header className="page-hero">
      <span className="section-eyebrow">HỖ TRỢ</span>
      <h1>Câu hỏi thường gặp</h1>
      <p>Không tìm thấy câu trả lời? <Link to="/contact">Gửi câu hỏi cho chúng tôi</Link>.</p>
    </header>
    <section className="home-section faq-page">
      {FAQ_GROUPS.map(([group, items]) => (
        <div key={group} className="faq-group">
          <h2>{group}</h2>
          <div className="faq-list">
            {items.map(([question, answer]) => <details key={question}><summary>{question}</summary><p>{answer}</p></details>)}
          </div>
        </div>
      ))}
    </section>
  </main>;
}

function LegalPage({ title, children }) {
  useTitle(title);
  return <main className="marketing">
    <header className="page-hero">
      <span className="section-eyebrow">PHÁP LÝ</span>
      <h1>{title}</h1>
      <p>Cập nhật lần cuối: {LEGAL_UPDATED}</p>
    </header>
    <article className="legal">{children}</article>
  </main>;
}

export function TermsPage() {
  return <LegalPage title="Điều khoản sử dụng">
    <p>Khi tạo tài khoản hoặc sử dụng {SITE_NAME}, bạn đồng ý với các điều khoản dưới đây.</p>
    <h2>1. Tài khoản</h2>
    <ul>
      <li>Bạn chịu trách nhiệm bảo mật thông tin đăng nhập và mọi hoạt động trong tài khoản của mình.</li>
      <li>Thông tin đăng ký phải chính xác. Mỗi người không nên tạo nhiều tài khoản để nhận credit miễn phí.</li>
      <li>Chúng tôi có thể tạm khóa tài khoản vi phạm điều khoản này.</li>
    </ul>
    <h2>2. Credit và thanh toán</h2>
    <ul>
      <li>Credit dùng để tạo nội dung trên {SITE_NAME}, không quy đổi thành tiền mặt và không chuyển nhượng.</li>
      <li>Credit chỉ bị trừ cho yêu cầu tạo nội dung; yêu cầu không thành công được hoàn credit tự động.</li>
      <li>Thanh toán được xử lý bởi cổng thanh toán bên thứ ba. Nếu bạn bị trừ tiền nhưng không nhận được credit, hãy liên hệ để được kiểm tra và xử lý.</li>
      <li>Giá credit có thể thay đổi; giá áp dụng là giá hiển thị tại thời điểm bạn tạo nội dung hoặc thanh toán.</li>
    </ul>
    <h2>3. Nội dung bị cấm</h2>
    <p>Bạn không được dùng dịch vụ để tạo hoặc xuất bản nội dung:</p>
    <ul>
      <li>vi phạm pháp luật Việt Nam, kích động bạo lực, thù ghét hoặc phân biệt đối xử;</li>
      <li>khiêu dâm, đặc biệt là bất kỳ nội dung tình dục nào liên quan đến trẻ vị thành niên;</li>
      <li>mạo danh cá nhân, tổ chức, hoặc lừa đảo, giả mạo thông tin;</li>
      <li>xâm phạm quyền sở hữu trí tuệ, quyền hình ảnh hoặc quyền riêng tư của người khác.</li>
    </ul>
    <p>Chúng tôi có quyền gỡ website đã xuất bản và khóa tài khoản vi phạm.</p>
    <h2>4. Quyền đối với nội dung</h2>
    <ul>
      <li>Bạn giữ quyền đối với nội dung mô tả bạn nhập và, trong phạm vi pháp luật và điều khoản của nhà cung cấp mô hình AI cho phép, đối với kết quả được tạo.</li>
      <li>Nội dung do AI tạo có thể tương tự nội dung của người khác. Bạn chịu trách nhiệm kiểm tra trước khi sử dụng cho mục đích thương mại.</li>
      <li>Website bạn xuất bản sẽ công khai với mọi người cho đến khi bạn gỡ xuất bản hoặc xóa.</li>
    </ul>
    <h2>5. Giới hạn trách nhiệm</h2>
    <p>Dịch vụ được cung cấp theo hiện trạng. Kết quả do AI tạo có thể không chính xác hoặc không như mong đợi. Chúng tôi không chịu trách nhiệm cho thiệt hại phát sinh từ việc sử dụng nội dung được tạo.</p>
    <h2>6. Thay đổi điều khoản</h2>
    <p>Chúng tôi có thể cập nhật điều khoản này. Ngày cập nhật được ghi ở đầu trang; việc tiếp tục sử dụng dịch vụ đồng nghĩa với việc bạn chấp nhận phiên bản mới.</p>
    <p>Mọi thắc mắc, vui lòng gửi qua trang <Link to="/contact">Liên hệ</Link>.</p>
  </LegalPage>;
}

export function PrivacyPage() {
  return <LegalPage title="Chính sách bảo mật">
    <p>Trang này mô tả dữ liệu {SITE_NAME} thu thập, lý do thu thập và quyền của bạn đối với dữ liệu đó.</p>
    <h2>1. Dữ liệu chúng tôi lưu</h2>
    <ul>
      <li><strong>Tài khoản:</strong> họ tên, email, mật khẩu đã được mã hóa một chiều (chúng tôi không biết mật khẩu của bạn), vai trò, số dư credit, thời điểm đăng nhập gần nhất.</li>
      <li><strong>Nội dung tạo:</strong> mô tả bạn nhập, cài đặt đã chọn, và tệp kết quả (ảnh, video, nội dung website).</li>
      <li><strong>Thanh toán:</strong> gói đã mua, số tiền, trạng thái và mã giao dịch do cổng thanh toán cung cấp. Chúng tôi không lưu số thẻ hay thông tin tài khoản ngân hàng.</li>
      <li><strong>Liên hệ:</strong> họ tên, email và nội dung bạn gửi qua biểu mẫu liên hệ.</li>
      <li><strong>Email giao dịch:</strong> chúng tôi gửi email xác thực tài khoản, đặt lại mật khẩu, cảnh báo khi mật khẩu thay đổi và biên nhận thanh toán. Chúng tôi không gửi email quảng cáo.</li>
    </ul>
    <h2>2. Mục đích sử dụng</h2>
    <ul>
      <li>Cung cấp dịch vụ: tạo nội dung, lưu thư viện, xuất bản website, quản lý credit.</li>
      <li>Xử lý thanh toán và hỗ trợ khi có sự cố.</li>
      <li>Bảo vệ hệ thống: giới hạn tần suất yêu cầu, phát hiện lạm dụng.</li>
      <li>Trả lời các câu hỏi bạn gửi.</li>
    </ul>
    <h2>3. Chia sẻ với bên thứ ba</h2>
    <ul>
      <li><strong>Nhà cung cấp mô hình AI (Pollinations):</strong> nhận nội dung mô tả để tạo kết quả. Không nhận email hay thông tin tài khoản của bạn.</li>
      <li><strong>Cổng thanh toán (payOS):</strong> xử lý giao dịch theo chính sách bảo mật của cổng thanh toán.</li>
    </ul>
    <p>Chúng tôi không bán dữ liệu cá nhân và không dùng công cụ quảng cáo hay theo dõi của bên thứ ba.</p>
    <h2>4. Cookie và lưu trữ trên trình duyệt</h2>
    <p>Chúng tôi dùng một cookie phiên đăng nhập (có hiệu lực tối đa 7 ngày) và bộ nhớ phiên của trình duyệt để tiếp tục theo dõi yêu cầu đang tạo. Không có cookie quảng cáo.</p>
    <h2>5. Thời gian lưu trữ</h2>
    <ul>
      <li>Kết quả trong Thư viện được lưu cho đến khi bạn xóa. Khi xóa, tệp bị xóa vĩnh viễn khỏi máy chủ.</li>
      <li>Lịch sử credit và giao dịch thanh toán được giữ lại để đối soát, kể cả khi bạn xóa nội dung liên quan.</li>
    </ul>
    <h2>6. Quyền của bạn</h2>
    <p>Tại trang <Link to="/account">Tài khoản</Link>, bạn có thể tự sửa thông tin, tải về toàn bộ dữ liệu của mình (định dạng JSON) và xóa vĩnh viễn tài khoản. Khi xóa, ảnh, video và website của bạn bị xóa; thông tin cá nhân được ẩn danh hóa và chỉ lịch sử giao dịch được giữ lại để đối soát. Mọi yêu cầu khác, vui lòng gửi qua trang <Link to="/contact">Liên hệ</Link>.</p>
    <h2>7. Bảo mật</h2>
    <p>Mật khẩu được băm bằng PBKDF2, phiên đăng nhập được ký bảo mật, kết quả của bạn chỉ chủ tài khoản truy cập được, và khóa truy cập các dịch vụ bên ngoài chỉ nằm trên máy chủ.</p>
  </LegalPage>;
}

export function NewsListPage() {
  useTitle("Tin tức & Hướng dẫn");
  const [searchParams, setSearchParams] = useSearchParams();
  const category = searchParams.get("category") || "";
  const search = searchParams.get("q") || "";
  const [searchValue, setSearchValue] = useState(search);
  const [categories, setCategories] = useState([]);
  const [items, setItems] = useState(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState("");
  const [loadingMore, setLoadingMore] = useState(false);
  const pageSize = 10;

  useEffect(() => setSearchValue(search), [search]);

  async function load(offset) {
    const params = new URLSearchParams({ limit: String(pageSize), offset: String(offset) });
    if (category) params.set("category", category);
    if (search) params.set("search", search);
    return api(`/api/posts?${params}`);
  }

  useEffect(() => {
    let active = true;
    api("/api/posts/categories").then((result) => active && setCategories(result.items)).catch(() => {});
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setItems(null);
    setError("");
    load(0)
      .then((result) => {
        if (!active) return;
        setItems(result.items);
        setTotal(result.total);
      })
      .catch((requestError) => active && setError(requestError.message));
    return () => {
      active = false;
    };
  }, [category, search]);

  function updateParams(values) {
    const next = new URLSearchParams(searchParams);
    Object.entries(values).forEach(([key, value]) => value ? next.set(key, value) : next.delete(key));
    setSearchParams(next);
  }

  async function more() {
    if (loadingMore) return;
    setLoadingMore(true);
    try {
      const result = await load(items.length);
      setItems((current) => [...current, ...result.items]);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoadingMore(false);
    }
  }

  const labels = { guide: "Hướng dẫn", update: "Cập nhật", news: "Tin tức" };

  return <main className="marketing news-page">
    <header className="page-hero news-page-hero">
      <span className="section-eyebrow">BLOG</span>
      <h1>Tin tức & Hướng dẫn</h1>
      <p>Cập nhật tính năng mới và mẹo để tạo nội dung tốt hơn với AI.</p>
    </header>
    <section className="home-section news-list-section">
      <form className="news-search" onSubmit={(event) => { event.preventDefault(); updateParams({ q: searchValue.trim() }); }}>
        <label className="sr-only" htmlFor="news-search">Tìm tiêu đề hoặc tóm tắt</label>
        <input id="news-search" value={searchValue} onChange={(event) => setSearchValue(event.target.value)} placeholder="Tìm tiêu đề hoặc tóm tắt…" />
        <button className="library-filter" type="submit">Tìm</button>
      </form>
      <div className="library-filters news-filters">
        {[["", "Tất cả"], ...categories.map(({ category: value }) => [value, labels[value] || value])].map(([value, label]) => (
          <button key={value || "all"} type="button" className={`library-filter${category === value ? " is-selected" : ""}`} aria-pressed={category === value} onClick={() => updateParams({ category: value })}>{label}</button>
        ))}
      </div>
      {error && <p className="login-error" role="alert">{error}</p>}
      {items === null && !error && <p className="library-loading">Đang tải bài viết…</p>}
      {items?.length === 0 && <div className="news-empty"><p>Không tìm thấy bài viết phù hợp.</p><button type="button" className="library-filter" onClick={() => { setSearchValue(""); setSearchParams({}); }}>Xóa bộ lọc</button></div>}
      <div className="post-grid news-grid">{items?.map((post, index) => <PostCard key={post.id} post={post} featured={index === 0} />)}</div>
      {items && items.length < total && <div className="section-more"><button type="button" className="library-filter" disabled={loadingMore} onClick={more}>{loadingMore ? "Đang tải…" : "Xem thêm"}</button></div>}
    </section>
  </main>;
}

export function NewsDetailPage() {
  const { slug } = useParams();
  const [post, setPost] = useState(null);
  const [error, setError] = useState("");
  useTitle(post?.title || "Tin tức");

  useEffect(() => {
    let active = true;
    setPost(null);
    setError("");
    api(`/api/posts/${slug}`)
      .then((result) => active && setPost(result))
      .catch((requestError) => active && setError(requestError.status === 404 ? "Không tìm thấy bài viết này." : requestError.message));
    window.scrollTo(0, 0);
    return () => {
      active = false;
    };
  }, [slug]);

  return <main className="marketing">
    {error && <section className="page-hero"><h1>{error}</h1><p><Link to="/news">← Về trang Tin tức</Link></p></section>}
    {!post && !error && <p className="library-loading">Đang tải…</p>}
    {post && <>
      <article className="post-article">
        <Link to="/news" className="post-back">← Tin tức & Hướng dẫn</Link>
        <span className={`post-category category-${post.category}`}>{CATEGORY_LABELS[post.category]}</span>
        <h1>{post.title}</h1>
        <p className="post-meta">{formatDate(post.published_at)} · {post.reading_minutes} phút đọc</p>
        {post.excerpt && <p className="post-lead">{post.excerpt}</p>}
        <PostBody body={post.body} />
      </article>
      {post.related.length > 0 && <section className="home-section">
        <SectionHeading eyebrow="ĐỌC TIẾP" title="Bài viết liên quan" />
        <div className="post-grid">{post.related.map((item) => <PostCard key={item.id} post={item} />)}</div>
      </section>}
    </>}
  </main>;
}
