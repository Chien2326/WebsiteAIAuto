"""Vietnamese transactional email templates (plain text + simple HTML)."""

from html import escape

from app.core import config
from app.services.mailer import Email


BRAND = "C9Studio"


def _html(heading: str, paragraphs: list[str], button: tuple[str, str] | None = None, footnote: str = "") -> str:
    """paragraphs and footnote must already be escaped."""
    body = "".join(f'<p style="margin:0 0 14px;line-height:1.6">{text}</p>' for text in paragraphs)
    action = ""
    if button:
        label, url = button
        action = (
            f'<p style="margin:24px 0"><a href="{escape(url)}" '
            'style="display:inline-block;padding:12px 22px;border-radius:10px;background:#6d4dff;'
            f'color:#ffffff;text-decoration:none;font-weight:600">{escape(label)}</a></p>'
            '<p style="margin:0 0 14px;font-size:13px;color:#666">Nếu nút không hoạt động, '
            f'hãy mở liên kết sau: <br><a href="{escape(url)}" style="color:#6d4dff;word-break:break-all">{escape(url)}</a></p>'
        )
    note = f'<p style="margin:24px 0 0;font-size:12px;color:#888">{footnote}</p>' if footnote else ""
    return (
        '<!doctype html><html lang="vi"><body style="margin:0;background:#f4f4f7;font-family:Segoe UI,Arial,sans-serif;color:#1d1d24">'
        '<div style="max-width:560px;margin:0 auto;padding:32px 20px">'
        f'<div style="font-size:20px;font-weight:700;margin-bottom:18px">{BRAND}</div>'
        '<div style="background:#ffffff;border-radius:14px;padding:28px">'
        f'<h1 style="margin:0 0 16px;font-size:22px">{escape(heading)}</h1>{body}{action}{note}'
        "</div></div></body></html>"
    )


def _greeting(name: str) -> str:
    return f"Xin chào {name}," if name else "Xin chào,"


def verify_email(to: str, name: str, code: str) -> Email:
    text = (
        f"{_greeting(name)}\n\n"
        f"Cảm ơn bạn đã đăng ký {BRAND}. Nhập mã xác thực sau trên website:\n\n"
        f"{code}\n\n"
        "Mã có hiệu lực trong 10 phút và chỉ dùng được một lần. Nếu bạn không đăng ký tài khoản, hãy bỏ qua email này."
    )
    html = _html(
        "Xác thực địa chỉ email",
        [escape(_greeting(name)),
         f"Cảm ơn bạn đã đăng ký {BRAND}. Nhập mã xác thực sau trên website:",
         f'<strong style="font-size:30px;letter-spacing:8px">{escape(code)}</strong>'],
        None,
        "Mã có hiệu lực trong 10 phút và chỉ dùng được một lần. Nếu bạn không đăng ký tài khoản, hãy bỏ qua email này.",
    )
    return Email(to, f"Xác thực email của bạn - {BRAND}", text, html)


def reset_password(to: str, name: str, link: str) -> Email:
    text = (
        f"{_greeting(name)}\n\n"
        "Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản của bạn. "
        "Mở liên kết sau để đặt mật khẩu mới:\n\n"
        f"{link}\n\n"
        "Liên kết có hiệu lực trong 45 phút và chỉ dùng được một lần. "
        "Nếu bạn không yêu cầu, hãy bỏ qua email này; mật khẩu của bạn không thay đổi."
    )
    html = _html(
        "Đặt lại mật khẩu",
        [escape(_greeting(name)),
         "Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản của bạn."],
        ("Đặt mật khẩu mới", link),
        "Liên kết có hiệu lực trong 45 phút và chỉ dùng được một lần. Nếu bạn không yêu cầu, "
        "hãy bỏ qua email này; mật khẩu của bạn không thay đổi.",
    )
    return Email(to, f"Đặt lại mật khẩu - {BRAND}", text, html)


def password_changed(to: str, name: str) -> Email:
    reset_link = f"{config.PUBLIC_BASE_URL}/forgot-password"
    text = (
        f"{_greeting(name)}\n\n"
        f"Mật khẩu tài khoản {BRAND} của bạn vừa được thay đổi, và mọi thiết bị khác đã được đăng xuất.\n\n"
        f"Nếu không phải bạn thực hiện, hãy đặt lại mật khẩu ngay: {reset_link}"
    )
    html = _html(
        "Mật khẩu đã được thay đổi",
        [escape(_greeting(name)),
         f"Mật khẩu tài khoản {BRAND} của bạn vừa được thay đổi, và mọi thiết bị khác đã được đăng xuất."],
        ("Không phải tôi: đặt lại mật khẩu", reset_link),
    )
    return Email(to, f"Mật khẩu đã được thay đổi - {BRAND}", text, html)


def contact_reply(to: str, name: str, subject: str, reply: str) -> Email:
    safe_subject = " ".join(subject.replace("\r", " ").replace("\n", " ").split())
    safe_reply = escape(reply).replace("\n", "<br>")
    text = f"Xin chÃ o {name or 'báº¡n'},\n\n{reply}\n\nTrÃ¢n trá»ng,\n{BRAND}"
    html = _html(
        "Pháº£n há»“i yÃªu cáº§u há»— trá»£",
        [escape(f"Xin chÃ o {name or 'báº¡n'},"), safe_reply, "TrÃ¢n trá»ng,<br>C9Studio"],
        footnote=f"Pháº£n há»“i cho yÃªu cáº§u: {escape(safe_subject)}",
    )
    return Email(to, f"Re: {safe_subject}", text, html)


def payment_receipt(
    to: str,
    name: str,
    package_name: str,
    credits: int,
    amount_vnd: int,
    gateway: str,
    payment_id: str,
    paid_at: str,
) -> Email:
    amount = f"{amount_vnd:,}".replace(",", ".") + "đ"
    rows = [
        ("Gói", f"{package_name} · {credits} credit"),
        ("Số tiền", amount),
        ("Phương thức", gateway),
        ("Mã giao dịch", payment_id),
        ("Thời gian", paid_at),
    ]
    text = (
        f"{_greeting(name)}\n\nCảm ơn bạn đã mua credit. Chi tiết giao dịch:\n\n"
        + "\n".join(f"- {label}: {value}" for label, value in rows)
        + f"\n\n{credits} credit đã được cộng vào tài khoản của bạn.\n"
        f"Lịch sử giao dịch: {config.PUBLIC_BASE_URL}/billing"
    )
    table = "".join(
        f'<tr><td style="padding:6px 0;color:#666">{escape(label)}</td>'
        f'<td style="padding:6px 0;text-align:right;font-weight:600">{escape(value)}</td></tr>'
        for label, value in rows
    )
    html = _html(
        "Thanh toán thành công",
        [escape(_greeting(name)),
         f"Cảm ơn bạn đã mua credit. <strong>{credits} credit</strong> đã được cộng vào tài khoản của bạn.",
         f'<table style="width:100%;border-collapse:collapse;font-size:14px">{table}</table>'],
        ("Xem lịch sử giao dịch", f"{config.PUBLIC_BASE_URL}/billing"),
        "Email này là biên nhận giao dịch, không phải hóa đơn giá trị gia tăng.",
    )
    return Email(to, f"Biên nhận thanh toán {amount} - {BRAND}", text, html)
