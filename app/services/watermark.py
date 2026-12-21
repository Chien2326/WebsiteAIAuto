"""Create branded download copies without changing stored preview assets."""
import subprocess
import tempfile
from pathlib import Path

BRAND = "WebAutoC9"
MAX_VIDEO_PROCESS_SECONDS = 180


def watermark_image(asset_path: Path, content_type: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    with Image.open(asset_path) as source:
        image = source.convert("RGBA")
        width, height = image.size
        font_size = max(14, round(height * 0.022))
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", font_size)
        except OSError:
            font = ImageFont.load_default(size=font_size)
        bounds = font.getbbox(BRAND)
        text_width = bounds[2] - bounds[0]
        text_height = bounds[3] - bounds[1]
        pad_x = max(7, round(font_size * 0.42))
        pad_y = max(5, round(font_size * 0.28))
        badge = Image.new("RGBA", (text_width + 2 * pad_x, text_height + 2 * pad_y), (0, 0, 0, 0))
        draw = ImageDraw.Draw(badge)
        draw.rounded_rectangle((0, 0, badge.width - 1, badge.height - 1),
                               radius=max(4, round(font_size * 0.25)), fill=(0, 0, 0, 125))
        draw.text((pad_x, pad_y - bounds[1]), BRAND, font=font, fill=(255, 255, 255, 220))
        margin = max(8, round(min(width, height) * 0.018))
        image.alpha_composite(badge, (max(0, width - badge.width - margin),
                                      max(0, height - badge.height - margin)))
        output = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
        if content_type == "image/jpeg":
            image.convert("RGB").save(output, format="JPEG", quality=94, optimize=True)
        elif content_type == "image/webp":
            image.save(output, format="WEBP", quality=94, method=4)
        else:
            image.save(output, format="PNG", optimize=True)
        output.seek(0)
        return output.read()


def watermark_video(asset_path: Path) -> Path:
    import imageio_ffmpeg
    from PIL import Image, ImageDraw, ImageFont

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    frames = imageio_ffmpeg.read_frames(str(asset_path))
    try:
        metadata = next(frames)
    finally:
        frames.close()
    width, height = metadata.get("size", (0, 0))
    if width <= 0 or height <= 0:
        raise ValueError("Could not read source video dimensions.")

    font_size = max(14, round(height * 0.022))
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", font_size)
    except OSError:
        font = ImageFont.load_default(size=font_size)
    bounds = font.getbbox(BRAND)
    text_width, text_height = bounds[2] - bounds[0], bounds[3] - bounds[1]
    pad_x, pad_y = max(7, round(font_size * .42)), max(5, round(font_size * .28))
    badge = Image.new("RGBA", (text_width + 2 * pad_x, text_height + 2 * pad_y), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle((0, 0, badge.width - 1, badge.height - 1),
                           radius=max(4, round(font_size * .25)), fill=(0, 0, 0, 125))
    draw.text((pad_x, pad_y - bounds[1]), BRAND, font=font, fill=(255, 255, 255, 220))

    logo_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    logo_path = Path(logo_file.name)
    logo_file.close()
    output_file = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
    output_path = Path(output_file.name)
    output_file.close()
    try:
        badge.save(logo_path, format="PNG")
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(asset_path), "-i", str(logo_path),
            "-filter_complex",
            f"[1:v]format=rgba[logo];[0:v][logo]overlay=x=W-w-{max(8, round(width*.018))}:y=H-h-{max(8, round(height*.018))}:format=auto[outv]",
            "-map", "[outv]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(output_path),
        ]
        subprocess.run(command, check=True, capture_output=True, timeout=MAX_VIDEO_PROCESS_SECONDS)
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise ValueError("Watermarked video is empty.")
        return output_path
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        output_path.unlink(missing_ok=True)
        raise RuntimeError("Could not render the branded video download.") from error
    finally:
        logo_path.unlink(missing_ok=True)
