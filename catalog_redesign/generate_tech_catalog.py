from __future__ import annotations

import io
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import fitz
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


SOURCE_PDF = Path("/Users/a93775/Desktop/目录册/YZ CATALOG(1) (1).pdf")
OUTPUT_PDF = Path("/Users/a93775/Desktop/目录册/YZ CATALOG - Tech Optimized v6.pdf")
WORK_DIR = Path("/tmp/yz_catalog_tech")


FONT_HEAD = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"
FONT_UI = "/System/Library/Fonts/SFNSMono.ttf"


@dataclass(frozen=True)
class PageTheme:
    label: str
    accent_a: tuple[int, int, int]
    accent_b: tuple[int, int, int]


THEMES = [
    PageTheme("COMPANY PROFILE", (0, 126, 255), (0, 219, 222)),
    PageTheme("CATALOG CONTENTS", (47, 111, 255), (255, 77, 109)),
    PageTheme("MERCEDES-BENZ SERIES", (255, 63, 94), (255, 104, 126)),
    PageTheme("MERCEDES-BENZ SERIES", (255, 63, 94), (255, 104, 126)),
    PageTheme("MERCEDES-BENZ SERIES", (255, 63, 94), (255, 104, 126)),
    PageTheme("MERCEDES-BENZ / VOLVO", (255, 63, 94), (59, 130, 246)),
    PageTheme("VOLVO SERIES", (59, 130, 246), (0, 209, 255)),
    PageTheme("VOLVO / BPW", (59, 130, 246), (34, 197, 94)),
    PageTheme("BPW SERIES", (34, 197, 94), (113, 230, 150)),
    PageTheme("BPW SERIES", (34, 197, 94), (113, 230, 150)),
    PageTheme("BPW SERIES", (34, 197, 94), (113, 230, 150)),
    PageTheme("BPW SERIES", (34, 197, 94), (113, 230, 150)),
    PageTheme("SCANIA SERIES", (255, 136, 0), (255, 182, 59)),
    PageTheme("MAN SERIES", (0, 191, 255), (41, 242, 255)),
    PageTheme("ROR / YORK", (0, 191, 255), (243, 89, 170)),
    PageTheme("YORK / OST", (243, 89, 170), (181, 101, 74)),
    PageTheme("MAN / SAF", (0, 182, 163), (52, 95, 220)),
    PageTheme("SAF / DAF", (52, 95, 220), (214, 94, 76)),
    PageTheme("FUWA SERIES", (195, 221, 0), (236, 255, 87)),
    PageTheme("ENGINE / BRAKE KITS", (176, 137, 255), (219, 205, 0)),
]

COVER_THEME = PageTheme("TRAILER SPARE PARTS", (122, 148, 176), (198, 168, 96))


def ensure_dirs() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size=size)


def pt(value: int, scale: float) -> int:
    return max(1, int(round(value * scale)))


def render_pdf_page(page: fitz.Page, scale: float = 2.2) -> Image.Image:
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")


def extract_page_image(doc: fitz.Document, page_index: int) -> Image.Image:
    page = doc[page_index]
    images = page.get_images(full=True)
    if len(images) == 1:
        xref = images[0][0]
        meta = doc.extract_image(xref)
        return Image.open(io.BytesIO(meta["image"])).convert("RGB")
    return render_pdf_page(page, scale=4.8)


def trim_page(img: Image.Image) -> Image.Image:
    bg = img.getpixel((0, 0))
    diff = ImageChops.difference(img, Image.new("RGB", img.size, bg))
    bbox = diff.getbbox()
    if not bbox:
        return img

    left, top, right, bottom = bbox
    pad_x = int(img.width * 0.018)
    pad_y = int(img.height * 0.02)
    left = max(0, left - pad_x)
    top = max(0, top - pad_y)
    right = min(img.width, right + pad_x)
    bottom = min(img.height, bottom + pad_y)
    cropped = img.crop((left, top, right, bottom))

    # Remove the mostly decorative outer bleed so the product grid reads larger.
    margin_x = int(cropped.width * 0.018)
    margin_top = int(cropped.height * 0.02)
    margin_bottom = int(cropped.height * 0.028)
    return cropped.crop(
        (
            margin_x,
            margin_top,
            max(margin_x + 1, cropped.width - margin_x),
            max(margin_top + 1, cropped.height - margin_bottom),
        )
    )


def build_outer_white_mask(img: Image.Image, threshold: int = 243, sample_width: int = 420) -> Image.Image:
    sample_height = max(1, int(img.height * sample_width / img.width))
    small = img.resize((sample_width, sample_height), Image.Resampling.BILINEAR).convert("RGB")
    pixels = list(small.getdata())
    white = [
        1 if (r >= threshold and g >= threshold and b >= threshold) else 0
        for r, g, b in pixels
    ]
    visited = [0] * (sample_width * sample_height)
    queue: deque[tuple[int, int]] = deque()

    def enqueue_if_white(x: int, y: int) -> None:
        idx = y * sample_width + x
        if white[idx] and not visited[idx]:
            visited[idx] = 1
            queue.append((x, y))

    for x in range(sample_width):
        enqueue_if_white(x, 0)
        enqueue_if_white(x, sample_height - 1)
    for y in range(sample_height):
        enqueue_if_white(0, y)
        enqueue_if_white(sample_width - 1, y)

    while queue:
        x, y = queue.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < sample_width and 0 <= ny < sample_height:
                idx = ny * sample_width + nx
                if white[idx] and not visited[idx]:
                    visited[idx] = 1
                    queue.append((nx, ny))

    mask_small = Image.new("L", (sample_width, sample_height), 0)
    mask_small.putdata([255 if flag else 0 for flag in visited])
    mask = mask_small.resize(img.size, Image.Resampling.NEAREST)
    return mask.filter(ImageFilter.GaussianBlur(radius=max(2, img.width // 700)))


def light_tech_surface(size: tuple[int, int], theme: PageTheme, page_no: int) -> Image.Image:
    width, height = size
    base = make_vertical_gradient(size, (250, 253, 255), (233, 240, 248)).convert("RGBA")
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    grid_x = max(44, width // 28)
    grid_y = max(44, height // 18)
    for x in range(0, width, grid_x):
        draw.line((x, 0, x, height), fill=(*theme.accent_a, 18), width=1)
    for y in range(0, height, grid_y):
        draw.line((0, y, width, y), fill=(63, 83, 118, 14), width=1)

    draw.polygon(
        (
            (0, 0),
            (int(width * 0.36), 0),
            (int(width * 0.54), int(height * 0.28)),
            (int(width * 0.18), int(height * 0.38)),
            (0, int(height * 0.16)),
        ),
        fill=(*theme.accent_a, 24),
    )
    draw.polygon(
        (
            (int(width * 0.7), 0),
            (width, 0),
            (width, int(height * 0.56)),
            (int(width * 0.82), int(height * 0.64)),
            (int(width * 0.64), int(height * 0.2)),
        ),
        fill=(*theme.accent_b, 18),
    )

    center_x = int(width * 0.18)
    center_y = int(height * 0.62)
    max_radius = int(min(width, height) * 0.18)
    for step in range(5):
        radius = max_radius - step * max(8, max_radius // 6)
        draw.ellipse(
            (center_x - radius, center_y - radius, center_x + radius, center_y + radius),
            outline=(*theme.accent_a, max(18, 56 - step * 7)),
            width=1,
        )

    panel_x0 = int(width * 0.06)
    panel_y0 = int(height * 0.66)
    panel_x1 = int(width * 0.38)
    panel_y1 = int(height * 0.9)
    draw.rounded_rectangle(
        (panel_x0, panel_y0, panel_x1, panel_y1),
        radius=max(10, width // 90),
        fill=(*theme.accent_a, 14),
        outline=(*theme.accent_a, 46),
        width=1,
    )
    for idx in range(4):
        y = panel_y0 + int((idx + 1) * (panel_y1 - panel_y0) / 6)
        draw.line(
            (panel_x0 + int(width * 0.02), y, panel_x1 - int(width * 0.04), y),
            fill=(86, 112, 145, 60 if idx == 0 else 42),
            width=1,
        )
    for idx in range(3):
        block_x = panel_x0 + int(width * 0.02) + idx * int(width * 0.055)
        draw.rounded_rectangle(
            (block_x, panel_y1 - int(height * 0.055), block_x + int(width * 0.04), panel_y1 - int(height * 0.02)),
            radius=4,
            fill=(*theme.accent_b, 38),
        )

    strip_y = int(height * 0.22)
    draw.rounded_rectangle(
        (int(width * 0.64), strip_y, int(width * 0.9), strip_y + int(height * 0.06)),
        radius=max(8, width // 110),
        fill=(255, 255, 255, 60),
        outline=(*theme.accent_b, 44),
        width=1,
    )
    draw.line(
        (int(width * 0.67), strip_y + int(height * 0.03), int(width * 0.84), strip_y + int(height * 0.03)),
        fill=(*theme.accent_b, 90),
        width=2,
    )

    for col in range(7):
        for row in range(4):
            dot_x = int(width * 0.73) + col * max(10, width // 75)
            dot_y = int(height * 0.68) + row * max(10, height // 48)
            draw.ellipse((dot_x, dot_y, dot_x + 4, dot_y + 4), fill=(*theme.accent_b, 90))

    draw.line(
        (int(width * 0.08), int(height * 0.84), int(width * 0.3), int(height * 0.84)),
        fill=(*theme.accent_b, 90),
        width=2,
    )
    draw.line(
        (int(width * 0.68), int(height * 0.14), int(width * 0.88), int(height * 0.14)),
        fill=(*theme.accent_a, 80),
        width=2,
    )

    ui_font = load_font(FONT_UI, max(12, width // 85))
    head_font = load_font(FONT_HEAD, max(24, width // 22))
    draw.text((int(width * 0.07), int(height * 0.09)), f"SERIES // {page_no:02d}", fill=(104, 127, 158, 150), font=ui_font)
    draw.text((int(width * 0.07), int(height * 0.16)), theme.label, fill=(*theme.accent_a, 52), font=head_font)

    return Image.alpha_composite(base, overlay).convert("RGB")


def stylize_white_areas(img: Image.Image, theme: PageTheme, page_no: int) -> Image.Image:
    mask = build_outer_white_mask(img)
    stylized = light_tech_surface(img.size, theme, page_no)
    return Image.composite(stylized, img, mask)


def make_vertical_gradient(size: tuple[int, int], top_rgb: tuple[int, int, int], bottom_rgb: tuple[int, int, int]) -> Image.Image:
    width, height = size
    mask = Image.new("L", (1, height))
    mask.putdata([int(255 * (y / max(height - 1, 1))) for y in range(height)])
    mask = mask.resize(size)
    return Image.composite(Image.new("RGB", size, bottom_rgb), Image.new("RGB", size, top_rgb), mask)


def tech_background(size: tuple[int, int], accent_a: tuple[int, int, int], accent_b: tuple[int, int, int]) -> Image.Image:
    width, height = size
    base = make_vertical_gradient(size, (8, 14, 26), (16, 34, 58)).convert("RGBA")
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    for x in range(0, width, max(56, width // 28)):
        draw.line((x, 0, x, height), fill=(255, 255, 255, 15), width=1)
    for y in range(0, height, max(56, height // 20)):
        draw.line((0, y, width, y), fill=(255, 255, 255, 15), width=1)

    draw.polygon(
        (
            (0, 0),
            (int(width * 0.54), 0),
            (int(width * 0.78), int(height * 0.42)),
            (int(width * 0.22), int(height * 0.55)),
            (0, int(height * 0.22)),
        ),
        fill=(*accent_a, 42),
    )
    draw.polygon(
        (
            (int(width * 0.48), 0),
            (width, 0),
            (width, int(height * 0.82)),
            (int(width * 0.7), height),
            (int(width * 0.48), int(height * 0.36)),
        ),
        fill=(*accent_b, 26),
    )

    draw.rectangle((0, 0, width, pt(18, height / 1600)), fill=(*accent_a, 255))
    draw.rectangle((0, height - pt(18, height / 1600), width, height), fill=(*accent_b, 255))

    for step in range(8):
        offset = pt(24 + step * 18, width / 2400)
        draw.arc(
            (offset, offset, width - offset, height - offset),
            start=248,
            end=298,
            fill=(*accent_b, max(8, 60 - step * 6)),
            width=1,
        )

    draw.line(
        (pt(92, width / 2400), int(height * 0.12), int(width * 0.34), int(height * 0.12)),
        fill=(*accent_b, 210),
        width=pt(3, width / 2400),
    )
    draw.line(
        (int(width * 0.66), int(height * 0.88), width - pt(92, width / 2400), int(height * 0.88)),
        fill=(*accent_a, 210),
        width=pt(3, width / 2400),
    )

    return Image.alpha_composite(base, overlay).convert("RGB")


def add_glow(canvas: Image.Image, center: tuple[int, int], radius: int, color: tuple[int, int, int], alpha: int) -> None:
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow, "RGBA")
    cx, cy = center
    for step in range(6):
        current_radius = int(radius * (1 - step * 0.12))
        current_alpha = max(0, alpha - step * 26)
        draw.ellipse(
            (cx - current_radius, cy - current_radius, cx + current_radius, cy + current_radius),
            fill=(*color, current_alpha),
        )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(8, radius // 6)))
    canvas.paste(glow, (0, 0), glow)


def draw_brand_badge(canvas: Image.Image, box: tuple[int, int, int, int], theme: PageTheme) -> None:
    badge = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge, "RGBA")
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(
        box,
        radius=pt(20, canvas.size[0] / 2200),
        fill=(11, 20, 37, 230),
        outline=(*theme.accent_a, 255),
        width=pt(3, canvas.size[0] / 2200),
    )
    inset = pt(14, canvas.size[0] / 2200)
    draw.rounded_rectangle(
        (x0 + inset, y0 + inset, x1 - inset, y1 - inset),
        radius=pt(14, canvas.size[0] / 2200),
        outline=(*theme.accent_b, 220),
        width=pt(2, canvas.size[0] / 2200),
    )
    title_font = load_font(FONT_HEAD, pt(72, canvas.size[0] / 2200))
    sub_font = load_font(FONT_UI, pt(18, canvas.size[0] / 2200))
    draw.text((x0 + inset * 2, y0 + inset * 2), "YZ", fill=(243, 248, 255), font=title_font)
    draw.text((x0 + inset * 2, y1 - inset * 2 - pt(26, canvas.size[0] / 2200)), "SPARE PARTS", fill=theme.accent_a, font=sub_font)
    canvas.paste(badge, (0, 0), badge)


def draw_chip(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, fill: tuple[int, int, int], height: int, padding_x: int, font: ImageFont.FreeTypeFont) -> int:
    text_width = int(draw.textlength(text, font=font))
    width = text_width + padding_x * 2
    draw.rounded_rectangle((x, y, x + width, y + height), radius=height // 2, fill=fill)
    draw.text((x + padding_x, y + (height - font.size) // 2 - 2), text, fill=(10, 16, 26), font=font)
    return x + width


def make_preview_card(page_img: Image.Image, size: tuple[int, int], accent: tuple[int, int, int], angle: float) -> Image.Image:
    preview = trim_page(page_img)
    preview.thumbnail((size[0] - 30, size[1] - 30), Image.Resampling.LANCZOS)
    card = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(card, "RGBA")
    draw.rounded_rectangle((0, 0, size[0], size[1]), radius=24, fill=(248, 250, 252, 255), outline=(*accent, 255), width=3)
    card.paste(preview, ((size[0] - preview.width) // 2, (size[1] - preview.height) // 2), None)
    shadow = Image.new("RGBA", (size[0] + 40, size[1] + 40), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow, "RGBA")
    shadow_draw.rounded_rectangle((20, 20, size[0] + 20, size[1] + 20), radius=26, fill=(0, 0, 0, 130))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=18))
    composed = Image.new("RGBA", shadow.size, (0, 0, 0, 0))
    composed.paste(shadow, (0, 0), shadow)
    composed.paste(card, (20, 20), card)
    return composed.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)


def crop_relative(img: Image.Image, box: tuple[float, float, float, float]) -> Image.Image:
    width, height = img.size
    left = int(width * box[0])
    top = int(height * box[1])
    right = int(width * box[2])
    bottom = int(height * box[3])
    return img.crop((left, top, right, bottom))


def make_cover_feature_card(
    page_img: Image.Image,
    crop_box: tuple[float, float, float, float],
    title: str,
    subtitle: str,
    accent: tuple[int, int, int],
    size: tuple[int, int],
) -> Image.Image:
    preview = crop_relative(trim_page(page_img), crop_box).convert("RGB")
    card = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(card, "RGBA")
    draw.rounded_rectangle((0, 0, size[0], size[1]), radius=24, fill=(9, 18, 34, 225), outline=(*accent, 240), width=2)
    draw.rounded_rectangle((10, 10, size[0] - 10, size[1] - 10), radius=18, outline=(255, 255, 255, 60), width=1)
    preview_area = (14, 14, size[0] - 14, size[1] - 66)
    preview.thumbnail((preview_area[2] - preview_area[0], preview_area[3] - preview_area[1]), Image.Resampling.LANCZOS)
    px = preview_area[0] + ((preview_area[2] - preview_area[0]) - preview.width) // 2
    py = preview_area[1] + ((preview_area[3] - preview_area[1]) - preview.height) // 2
    card.paste(preview, (px, py))
    draw.rectangle((16, size[1] - 57, 90, size[1] - 50), fill=accent)
    title_font = load_font(FONT_HEAD, max(22, size[0] // 12))
    sub_font = load_font(FONT_UI, max(12, size[0] // 28))
    draw.text((16, size[1] - 50), title, fill=(244, 249, 255), font=title_font)
    draw.text((16, size[1] - 24), subtitle, fill=(156, 176, 199), font=sub_font)
    return card


def make_business_cover_tile(
    page_img: Image.Image,
    crop_box: tuple[float, float, float, float],
    title: str,
    subtitle: str,
    size: tuple[int, int],
    theme: PageTheme,
) -> Image.Image:
    preview = crop_relative(trim_page(page_img), crop_box).convert("RGB")
    preview.thumbnail((size[0] - 30, size[1] - 86), Image.Resampling.LANCZOS)

    card = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(card, "RGBA")
    draw.rounded_rectangle(
        (0, 0, size[0], size[1]),
        radius=20,
        fill=(10, 18, 30, 232),
        outline=(*theme.accent_a, 180),
        width=1,
    )
    draw.rounded_rectangle(
        (10, 10, size[0] - 10, size[1] - 10),
        radius=16,
        outline=(255, 255, 255, 42),
        width=1,
    )
    draw.rectangle((18, size[1] - 58, size[0] - 18, size[1] - 57), fill=(*theme.accent_a, 44))
    draw.rectangle((18, size[1] - 58, 88, size[1] - 54), fill=theme.accent_b)

    px = (size[0] - preview.width) // 2
    py = 16 + ((size[1] - 88) - preview.height) // 2
    card.paste(preview, (px, py))

    title_font = load_font(FONT_HEAD, max(20, size[0] // 12))
    sub_font = load_font(FONT_UI, max(11, size[0] // 32))
    draw.text((18, size[1] - 50), title, fill=(244, 247, 251), font=title_font)
    draw.text((18, size[1] - 24), subtitle, fill=(165, 181, 198), font=sub_font)
    return card


def draw_trailer_blueprint(canvas: Image.Image, box: tuple[int, int, int, int], theme: PageTheme) -> None:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    width = canvas.size[0]
    ui_font = load_font(FONT_UI, pt(16, width / 2200))
    head_font = load_font(FONT_HEAD, pt(28, width / 2200))

    x0, y0, x1, y1 = box
    bw = x1 - x0
    bh = y1 - y0
    body_top = y0 + int(bh * 0.30)
    body_bottom = y0 + int(bh * 0.46)
    front_x = x0 + int(bw * 0.10)
    rear_x = x0 + int(bw * 0.90)

    draw.rounded_rectangle(
        box,
        radius=pt(30, width / 2200),
        fill=(8, 18, 33, 118),
        outline=(*theme.accent_a, 120),
        width=1,
    )
    draw.rounded_rectangle(
        (x0 + 14, y0 + 14, x1 - 14, y1 - 14),
        radius=pt(24, width / 2200),
        outline=(255, 255, 255, 50),
        width=1,
    )

    for x in range(x0 + 24, x1 - 12, max(24, bw // 18)):
        draw.line((x, y0 + 18, x, y1 - 18), fill=(*theme.accent_a, 18), width=1)
    for y in range(y0 + 18, y1 - 12, max(24, bh // 10)):
        draw.line((x0 + 18, y, x1 - 18, y), fill=(255, 255, 255, 14), width=1)

    trailer_points = [
        (front_x, body_top + int(bh * 0.02)),
        (x0 + int(bw * 0.52), body_top),
        (rear_x, body_top + int(bh * 0.03)),
        (rear_x - int(bw * 0.02), body_bottom),
        (x0 + int(bw * 0.23), body_bottom),
        (front_x + int(bw * 0.04), body_bottom + int(bh * 0.03)),
        (front_x - int(bw * 0.02), body_bottom + int(bh * 0.03)),
    ]
    draw.line(trailer_points + [trailer_points[0]], fill=(242, 248, 255, 210), width=3, joint="curve")
    draw.line(
        [(front_x + int(bw * 0.01), body_top + int(bh * 0.06)), (rear_x - int(bw * 0.03), body_top + int(bh * 0.06))],
        fill=(*theme.accent_a, 180),
        width=2,
    )
    draw.line(
        [(x0 + int(bw * 0.20), body_bottom), (x0 + int(bw * 0.76), body_bottom)],
        fill=(242, 248, 255, 190),
        width=2,
    )

    leg_x = x0 + int(bw * 0.24)
    draw.line((leg_x, body_bottom, leg_x, y0 + int(bh * 0.76)), fill=(242, 248, 255, 180), width=3)
    draw.line((leg_x + int(bw * 0.03), body_bottom, leg_x + int(bw * 0.03), y0 + int(bh * 0.73)), fill=(242, 248, 255, 150), width=2)
    draw.line((leg_x - int(bw * 0.02), y0 + int(bh * 0.77), leg_x + int(bw * 0.05), y0 + int(bh * 0.77)), fill=(*theme.accent_b, 180), width=2)

    kingpin_x = x0 + int(bw * 0.08)
    kingpin_y = body_bottom + int(bh * 0.06)
    draw.line((kingpin_x, body_bottom + int(bh * 0.03), kingpin_x - int(bw * 0.04), kingpin_y), fill=(*theme.accent_a, 180), width=2)
    draw.ellipse((kingpin_x - 6, kingpin_y - 6, kingpin_x + 6, kingpin_y + 6), fill=theme.accent_b)

    axle_y = y0 + int(bh * 0.64)
    axle_positions = [x0 + int(bw * 0.60), x0 + int(bw * 0.72), x0 + int(bw * 0.84)]
    draw.line((axle_positions[0] - int(bw * 0.05), axle_y - int(bh * 0.04), axle_positions[-1] + int(bw * 0.05), axle_y - int(bh * 0.04)), fill=(*theme.accent_a, 175), width=2)
    for axle_x in axle_positions:
        draw.arc((axle_x - 36, axle_y - 58, axle_x + 36, axle_y - 2), start=210, end=330, fill=(242, 248, 255, 180), width=2)
        draw.line((axle_x, axle_y - int(bh * 0.04), axle_x, axle_y - int(bh * 0.01)), fill=(*theme.accent_b, 180), width=2)
        draw.ellipse((axle_x - 38, axle_y - 4, axle_x + 38, axle_y + 72), outline=(242, 248, 255, 210), width=3)
        draw.ellipse((axle_x - 22, axle_y + 12, axle_x + 22, axle_y + 56), outline=(*theme.accent_a, 220), width=2)
        draw.ellipse((axle_x - 8, axle_y + 26, axle_x + 8, axle_y + 42), fill=theme.accent_b)

    label_color = (176, 197, 218)
    draw.text((x0 + int(bw * 0.09), y0 + int(bh * 0.10)), "TRAILER AXLE SYSTEM", fill=(244, 249, 255), font=head_font)
    draw.text((x0 + int(bw * 0.09), y0 + int(bh * 0.17)), "wheel end / suspension / brake service", fill=label_color, font=ui_font)

    callouts = [
        ((x0 + int(bw * 0.31), y0 + int(bh * 0.21)), (x0 + int(bw * 0.48), body_top + int(bh * 0.05)), "MAIN BEAM"),
        ((x0 + int(bw * 0.16), y0 + int(bh * 0.80)), (leg_x + 4, y0 + int(bh * 0.75)), "SUPPORT LEG"),
        ((x0 + int(bw * 0.62), y0 + int(bh * 0.86)), (axle_positions[1], axle_y + 24), "BRAKE / HUB"),
        ((x0 + int(bw * 0.80), y0 + int(bh * 0.24)), (axle_positions[-1], axle_y - 34), "SUSPENSION"),
    ]
    for text_pos, anchor, label in callouts:
        draw.line((text_pos[0], text_pos[1], anchor[0], anchor[1]), fill=(*theme.accent_a, 150), width=1)
        draw.ellipse((anchor[0] - 4, anchor[1] - 4, anchor[0] + 4, anchor[1] + 4), fill=theme.accent_b)
        draw.text((text_pos[0], text_pos[1] - 18), label, fill=label_color, font=ui_font)

    canvas.paste(overlay, (0, 0), overlay)


def compose_cover(rendered_pages: list[Image.Image]) -> Image.Image:
    width, height = rendered_pages[0].size
    canvas = make_vertical_gradient((width, height), (8, 14, 24), (19, 28, 40))
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")

    draw.rectangle((0, 0, width, pt(18, height / 1600)), fill=(*COVER_THEME.accent_a, 255))
    draw.rectangle((0, height - pt(14, height / 1600), width, height), fill=(*COVER_THEME.accent_b, 255))

    draw.polygon(
        (
            (0, 0),
            (int(width * 0.46), 0),
            (int(width * 0.74), int(height * 0.46)),
            (int(width * 0.24), int(height * 0.72)),
            (0, int(height * 0.28)),
        ),
        fill=(20, 52, 76, 78),
    )
    draw.polygon(
        (
            (int(width * 0.48), 0),
            (width, 0),
            (width, height),
            (int(width * 0.75), height),
            (int(width * 0.60), int(height * 0.28)),
        ),
        fill=(23, 32, 44, 126),
    )

    for x in range(0, width, max(58, width // 28)):
        draw.line((x, 0, x, height), fill=(*COVER_THEME.accent_a, 16), width=1)
    for y in range(0, height, max(56, height // 18)):
        draw.line((0, y, width, y), fill=(255, 255, 255, 8), width=1)

    add_glow(canvas, (int(width * 0.18), int(height * 0.28)), int(width * 0.18), COVER_THEME.accent_a, 30)
    add_glow(canvas, (int(width * 0.80), int(height * 0.30)), int(width * 0.20), COVER_THEME.accent_b, 18)
    canvas.paste(overlay, (0, 0), overlay)

    left = pt(110, width / 2200)
    top = pt(92, height / 1500)
    title_font = load_font(FONT_HEAD, pt(116, width / 2200))
    title_font_2 = load_font(FONT_HEAD, pt(88, width / 2200))
    label_font = load_font(FONT_UI, pt(20, width / 2200))
    sub_font = load_font(FONT_UI, pt(25, width / 2200))
    small_font = load_font(FONT_UI, pt(18, width / 2200))
    micro_font = load_font(FONT_UI, pt(15, width / 2200))

    text_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    text_draw = ImageDraw.Draw(text_layer, "RGBA")
    text_draw.line((left, top, left + pt(420, width / 2200), top), fill=(*COVER_THEME.accent_b, 255), width=pt(3, width / 2200))
    text_draw.rectangle((left, top + pt(28, height / 1500), left + pt(132, width / 2200), top + pt(31, height / 1500)), fill=(*COVER_THEME.accent_a, 210))

    text_draw.text((left, top + pt(18, height / 1500)), "YZ SPARE PARTS / PRODUCT PORTFOLIO", fill=(155, 171, 189), font=label_font)
    text_draw.text((left, top + pt(82, height / 1500)), "TRAILER", fill=(243, 247, 252), font=title_font)
    text_draw.text((left, top + pt(188, height / 1500)), "SPARE PARTS", fill=(243, 247, 252), font=title_font)
    text_draw.text((left, top + pt(298, height / 1500)), "CATALOG", fill=COVER_THEME.accent_b, font=title_font_2)
    text_draw.text(
        (left, top + pt(382, height / 1500)),
        "AXLE SYSTEMS // WHEEL END // BUSHINGS // BRAKE REPAIR KITS",
        fill=(205, 216, 228),
        font=sub_font,
    )
    text_draw.text(
        (left, top + pt(434, height / 1500)),
        "A MORE PREMIUM BUSINESS-STYLE COVER FOR SEMI-TRAILER PARTS. INNER PRODUCT DATA REMAINS UNCHANGED.",
        fill=(142, 158, 176),
        font=label_font,
    )

    meta_y = top + pt(518, height / 1500)
    meta_w = pt(480, width / 2200)
    meta_h = pt(192, height / 1500)
    text_draw.rounded_rectangle(
        (left, meta_y, left + meta_w, meta_y + meta_h),
        radius=pt(26, width / 2200),
        fill=(8, 14, 24, 155),
        outline=(*COVER_THEME.accent_a, 120),
        width=1,
    )
    text_draw.rounded_rectangle(
        (left + pt(14, width / 2200), meta_y + pt(14, height / 1500), left + meta_w - pt(14, width / 2200), meta_y + meta_h - pt(14, height / 1500)),
        radius=pt(18, width / 2200),
        outline=(255, 255, 255, 34),
        width=1,
    )
    text_draw.text((left + pt(22, width / 2200), meta_y + pt(20, height / 1500)), "COVER HIGHLIGHTS", fill=(238, 243, 249), font=label_font)
    highlight_lines = [
        "01  TRAILER-FOCUSED VISUAL IDENTITY",
        "02  REFINED AXLE / WHEEL END BLUEPRINT GRAPHIC",
        "03  PREMIUM PRODUCT STRIP FOR CORE SPARE PARTS",
        "04  SUITABLE FOR EXPORT CATALOG PRESENTATION",
    ]
    for idx, line in enumerate(highlight_lines):
        y = meta_y + pt(62 + idx * 30, height / 1500)
        text_draw.text((left + pt(24, width / 2200), y), line, fill=(169, 184, 199), font=micro_font)

    text_draw.text((left, height - pt(150, height / 1500)), "TRAILER AXLE PARTS  |  HUB CAPS  |  DUST COVERS  |  OIL SEALS  |  BRAKE KITS", fill=(212, 221, 231), font=label_font)
    text_draw.text((left, height - pt(115, height / 1500)), "BPW / SAF / YORK / ROR / FUWA / OTHER SERIES ALREADY INCLUDED IN THE INNER PAGES.", fill=(139, 156, 174), font=small_font)
    text_draw.text((left, height - pt(86, height / 1500)), "YZ SPARE PARTS", fill=(*COVER_THEME.accent_b, 255), font=small_font)
    text_draw.text((left + pt(124, width / 2200), height - pt(86, height / 1500)), "TRAILER PARTS CATALOG", fill=(142, 158, 176), font=small_font)
    canvas.paste(text_layer, (0, 0), text_layer)

    draw_brand_badge(
        canvas,
        (
            width - pt(268, width / 2200),
            pt(72, height / 1500),
            width - pt(86, width / 2200),
            pt(236, height / 1500),
        ),
        COVER_THEME,
    )

    hero_panel = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    hero_draw = ImageDraw.Draw(hero_panel, "RGBA")
    panel = (
        int(width * 0.50),
        int(height * 0.14),
        int(width * 0.92),
        int(height * 0.61),
    )
    hero_draw.rounded_rectangle(panel, radius=pt(34, width / 2200), fill=(9, 16, 28, 132), outline=(*COVER_THEME.accent_a, 120), width=1)
    hero_draw.rounded_rectangle((panel[0] + 14, panel[1] + 14, panel[2] - 14, panel[3] - 14), radius=pt(26, width / 2200), outline=(255, 255, 255, 34), width=1)
    hero_draw.text((panel[0] + pt(24, width / 2200), panel[1] + pt(24, height / 1500)), "TRAILER AXLE PLATFORM", fill=(238, 243, 249), font=label_font)
    hero_draw.text((panel[0] + pt(24, width / 2200), panel[1] + pt(56, height / 1500)), "STRUCTURE / SUSPENSION / HUB / BRAKE SERVICE", fill=(144, 160, 176), font=micro_font)
    canvas.paste(hero_panel, (0, 0), hero_panel)
    draw_trailer_blueprint(
        canvas,
        (
            int(width * 0.52),
            int(height * 0.20),
            int(width * 0.90),
            int(height * 0.57),
        ),
        COVER_THEME,
    )

    feature_band = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    band_draw = ImageDraw.Draw(feature_band, "RGBA")
    band = (
        int(width * 0.48),
        int(height * 0.68),
        int(width * 0.93),
        int(height * 0.89),
    )
    band_draw.rounded_rectangle(band, radius=pt(30, width / 2200), fill=(8, 14, 24, 118), outline=(*COVER_THEME.accent_b, 90), width=1)
    band_draw.text((band[0] + pt(24, width / 2200), band[1] + pt(20, height / 1500)), "CORE TRAILER SPARE PART CATEGORIES", fill=(238, 243, 249), font=label_font)
    band_draw.text((band[0] + pt(24, width / 2200), band[1] + pt(50, height / 1500)), "SELECTED FROM THE EXISTING INNER PAGES", fill=(144, 160, 176), font=micro_font)
    canvas.paste(feature_band, (0, 0), feature_band)

    feature_tiles = [
        (
            make_business_cover_tile(
                rendered_pages[2],
                (0.54, 0.14, 0.98, 0.83),
                "WHEEL END",
                "hub caps / dust covers",
                (pt(250, width / 2200), pt(146, height / 1500)),
                COVER_THEME,
            ),
            (band[0] + pt(22, width / 2200), band[1] + pt(74, height / 1500)),
        ),
        (
            make_business_cover_tile(
                rendered_pages[8],
                (0.04, 0.14, 0.52, 0.84),
                "BUSHINGS",
                "suspension / seal rings",
                (pt(250, width / 2200), pt(146, height / 1500)),
                COVER_THEME,
            ),
            (band[0] + pt(286, width / 2200), band[1] + pt(74, height / 1500)),
        ),
        (
            make_business_cover_tile(
                rendered_pages[19],
                (0.50, 0.12, 0.98, 0.84),
                "BRAKE KITS",
                "repair sets / service parts",
                (pt(250, width / 2200), pt(146, height / 1500)),
                COVER_THEME,
            ),
            (band[0] + pt(550, width / 2200), band[1] + pt(74, height / 1500)),
        ),
    ]
    for tile, position in feature_tiles:
        canvas.paste(tile, position, tile)

    return canvas


def add_header(draw: ImageDraw.ImageDraw, canvas: Image.Image, theme: PageTheme, page_no: int, total_pages: int) -> None:
    width, height = canvas.size
    title_font = load_font(FONT_HEAD, pt(52, width / 2200))
    label_font = load_font(FONT_UI, pt(22, width / 2200))
    small_font = load_font(FONT_UI, pt(17, width / 2200))

    left = pt(104, width / 2200)
    top = pt(72, height / 1500)
    draw.text((left, top), "YZ SPARE PARTS", fill=(245, 249, 255), font=title_font)
    draw.text(
        (left, top + pt(58, height / 1500)),
        "TECHNICAL CATALOG // ORIGINAL PRODUCT DATA PRESERVED",
        fill=(169, 184, 205),
        font=label_font,
    )

    chip_top = top + pt(120, height / 1500)
    chip_w = pt(390, width / 2200)
    chip_h = pt(54, height / 1500)
    draw.rounded_rectangle(
        (left, chip_top, left + chip_w, chip_top + chip_h),
        radius=pt(14, width / 2200),
        fill=(*theme.accent_a, 255),
    )
    draw.text((left + pt(18, width / 2200), chip_top + pt(12, height / 1500)), theme.label, fill=(10, 16, 26), font=label_font)

    page_label = f"PAGE {page_no:02d} / {total_pages:02d}"
    page_box_w = pt(220, width / 2200)
    page_box_h = pt(52, height / 1500)
    right = width - left
    draw.rounded_rectangle(
        (right - page_box_w, top, right, top + page_box_h),
        radius=pt(14, width / 2200),
        outline=(255, 255, 255),
        width=pt(2, width / 2200),
    )
    draw.text((right - page_box_w + pt(22, width / 2200), top + pt(12, height / 1500)), page_label, fill=(245, 249, 255), font=small_font)


def add_footer(draw: ImageDraw.ImageDraw, canvas: Image.Image, theme: PageTheme) -> None:
    width, height = canvas.size
    small_font = load_font(FONT_UI, pt(18, width / 2200))
    left = pt(104, width / 2200)
    baseline = height - pt(74, height / 1500)
    draw.text(
        (left, baseline),
        "LAYOUT UPGRADED FOR A CLEANER, MORE TECHNOLOGICAL PRESENTATION.",
        fill=(162, 176, 196),
        font=small_font,
    )
    draw.text(
        (width - pt(520, width / 2200), baseline),
        "SOURCE ARTWORK AND PRODUCT PARAMETERS RETAINED",
        fill=theme.accent_b,
        font=small_font,
    )


def place_content(canvas: Image.Image, content: Image.Image, theme: PageTheme, page_no: int) -> None:
    width, height = canvas.size
    content = trim_page(content)
    content = stylize_white_areas(content, theme, page_no)

    target_w = int(width * 0.88)
    target_h = int(height * 0.73)
    scale = min(target_w / content.width, target_h / content.height)
    placed = content.resize((int(content.width * scale), int(content.height * scale)), Image.Resampling.LANCZOS)

    frame_pad = pt(20, width / 2200)
    card_w = placed.width + frame_pad * 2
    card_h = placed.height + frame_pad * 2
    x = (width - card_w) // 2
    y = int(height * 0.18)

    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow, "RGBA")
    shadow_draw.rounded_rectangle(
        (x + pt(16, width / 2200), y + pt(16, width / 2200), x + card_w + pt(16, width / 2200), y + card_h + pt(16, width / 2200)),
        radius=pt(30, width / 2200),
        fill=(0, 0, 0, 140),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=pt(24, width / 2200)))
    canvas.paste(shadow, (0, 0), shadow)

    card = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    card_draw = ImageDraw.Draw(card, "RGBA")
    card_draw.rounded_rectangle(
        (x, y, x + card_w, y + card_h),
        radius=pt(30, width / 2200),
        fill=(248, 250, 252, 255),
        outline=(255, 255, 255, 230),
        width=pt(2, width / 2200),
    )
    card_draw.rounded_rectangle(
        (x + pt(10, width / 2200), y + pt(10, width / 2200), x + card_w - pt(10, width / 2200), y + card_h - pt(10, width / 2200)),
        radius=pt(24, width / 2200),
        outline=(*theme.accent_a, 210),
        width=pt(3, width / 2200),
    )
    card_draw.rectangle(
        (x + pt(26, width / 2200), y + pt(22, width / 2200), x + pt(290, width / 2200), y + pt(34, width / 2200)),
        fill=theme.accent_b,
    )
    card_draw.rectangle(
        (x + card_w - pt(290, width / 2200), y + card_h - pt(34, width / 2200), x + card_w - pt(26, width / 2200), y + card_h - pt(22, width / 2200)),
        fill=theme.accent_a,
    )
    canvas.paste(card, (0, 0), card)
    canvas.paste(placed, (x + frame_pad, y + frame_pad))


def compose_page(content: Image.Image, theme: PageTheme, page_no: int, total_pages: int) -> Image.Image:
    canvas = tech_background(content.size, theme.accent_a, theme.accent_b)
    place_content(canvas, content, theme, page_no)
    draw = ImageDraw.Draw(canvas, "RGBA")
    add_header(draw, canvas, theme, page_no, total_pages)
    add_footer(draw, canvas, theme)
    return canvas


def export_pdf(images: list[Image.Image], original_size: fitz.Rect, output_path: Path) -> None:
    doc = fitz.open()
    for image in images:
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=98, subsampling=0)
        img_rect = fitz.Rect(0, 0, original_size.width, original_size.height)
        page = doc.new_page(width=original_size.width, height=original_size.height)
        page.insert_image(img_rect, stream=buf.getvalue())
    doc.save(output_path, deflate=True)
    doc.close()


def main() -> None:
    ensure_dirs()
    src = fitz.open(SOURCE_PDF)
    rendered_pages: list[Image.Image] = []
    images: list[Image.Image] = []
    total_pages = src.page_count

    for idx in range(total_pages):
        rendered = extract_page_image(src, idx)
        rendered_pages.append(rendered)

    images.append(compose_cover(rendered_pages))

    for idx, rendered in enumerate(rendered_pages):
        theme = THEMES[idx] if idx < len(THEMES) else THEMES[-1]
        images.append(compose_page(rendered, theme, idx + 1, total_pages))

    export_pdf(images, src[0].rect, OUTPUT_PDF)
    src.close()
    print(f"Created: {OUTPUT_PDF}")


if __name__ == "__main__":
    main()
