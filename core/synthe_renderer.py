"""High-precision RGBA TV lower-third (synthé) renderer for Gabon Media Time."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from core.theme import ACCENT, SYNTHE_BLACK, resource_path

MIN_LINE1_FONT_SIZE = 20
MIN_LINE2_FONT_SIZE = 16


@dataclass
class SyntheTemplate:
    """Preset configuration for a GMT TV lower-third style."""

    id: str
    label: str
    line1_default: str
    line1_size: int
    line2_default: str
    line2_size: int
    accent_color: str = ACCENT
    layout: str = "standard"


SYNTHE_TEMPLATES: dict[str, SyntheTemplate] = {
    "reportage": SyntheTemplate(
        id="reportage",
        label="Synthé Reportage (Étiquette + Sujet)",
        line1_default="GABON",
        line1_size=66,
        line2_default="17 % DES JEUNES NI EN EMPLOI, NI EN ÉTUDES, NI EN FORMATION EN 2024",
        line2_size=51,
        accent_color=ACCENT,
        layout="standard",
    ),
    "intervenant": SyntheTemplate(
        id="intervenant",
        label="Synthé Intervenant (Nom + Fonction)",
        line1_default="DR. JEAN-BAPTISTE ONDO",
        line1_size=58,
        line2_default="ÉCONOMISTE — OBSERVATOIRE NATIONAL DE L'EMPLOI",
        line2_size=46,
        accent_color=ACCENT,
        layout="standard",
    ),
    "credit": SyntheTemplate(
        id="credit",
        label="Crédit Équipe (Journaliste / Montage)",
        line1_default="RÉDACTION GABON MEDIA TIME",
        line1_size=50,
        line2_default="JOURNALISTE : MARIE-CLAIRE MBOUMBA  |  MONTAGE : KEVIN NZIGOU",
        line2_size=42,
        accent_color=ACCENT,
        layout="standard",
    ),
    "micro_trottoir": SyntheTemplate(
        id="micro_trottoir",
        label="Synthé Micro Trottoir (Logo + Question)",
        line1_default="MICRO TROTTOIR",
        line1_size=66,
        line2_default="A 100 JOURS DU CHEF DE L'ETAT, AVEZ-VOUS PERÇU UNE ACCÉLÉRATION DES ROUTES EN BÉTON ?",
        line2_size=38,
        accent_color=ACCENT,
        layout="micro_trottoir",
    ),
    "grand_reportage": SyntheTemplate(
        id="grand_reportage",
        label="Synthé Le Grand Reportage (Logo + Lieu + Sujet)",
        line1_default="AYEME AGOULA",
        line1_size=42,
        line2_default="LIVRÉ AUX PACHYDERMES ET AU MANQUE D'INFRASTRUCTURES",
        line2_size=32,
        accent_color=ACCENT,
        layout="grand_reportage",
    ),
}

RESOLUTION_OPTIONS: list[tuple[str, int, int]] = [
    ("1920 × 1080 (Full HD)", 1920, 1080),
    ("1280 × 720 (HD)", 1280, 720),
]

PRESET_COLORS: list[tuple[str, str]] = [
    ("Vert GMT", "#0E8A68"),
    ("Alerte Rouge", "#C8102E"),
    ("Flash Info", "#D97706"),
    ("International", "#1D4ED8"),
]

_LINE1_FONT_CANDIDATES: list[tuple[str, str | None]] = [
    ("bahnschrift.ttf", "Bold SemiCondensed"),
    ("bahnschrift.ttf", "Bold Condensed"),
    ("ARIALNB.TTF", None),
    ("BebasNeue-Bold.ttf", None),
    ("BebasNeue-Regular.otf", None),
    ("BebasNeue-Regular.ttf", None),
    ("impact.ttf", None),
    ("arialbd.ttf", None),
    ("segoeuib.ttf", None),
    ("Arial Narrow Bold.ttf", None),
    ("DIN Condensed Bold.ttf", None),
    ("Arial Bold.ttf", None),
    ("HelveticaNeue.ttc", None),
    ("Helvetica.ttc", None),
    ("SFNS.ttf", None),
]

_LINE2_FONT_CANDIDATES: list[tuple[str, str | None]] = [
    ("bahnschrift.ttf", "SemiLight SemiCondensed"),
    ("bahnschrift.ttf", "Light SemiCondensed"),
    ("bahnschrift.ttf", "SemiCondensed"),
    ("bahnschrift.ttf", "Condensed"),
    ("ARIALN.TTF", None),
    ("segoeuib.ttf", None),
    ("segoeui.ttf", None),
    ("arial.ttf", None),
    ("calibrib.ttf", None),
    ("Arial Narrow.ttf", None),
    ("HelveticaNeue.ttc", None),
    ("Arial.ttf", None),
    ("Helvetica.ttc", None),
    ("SFNS.ttf", None),
]

_MICRO_BAR_FONT_CANDIDATES: list[tuple[str, str | None]] = [
    ("bahnschrift.ttf", "Bold Condensed"),
    ("ARIALNB.TTF", None),
    ("bahnschrift.ttf", "Bold SemiCondensed"),
    ("BebasNeue-Bold.ttf", None),
    ("BebasNeue-Regular.otf", None),
    ("segoeuib.ttf", None),
    ("arialbd.ttf", None),
    ("Arial Narrow Bold.ttf", None),
    ("DIN Condensed Bold.ttf", None),
    ("Arial Bold.ttf", None),
    ("HelveticaNeue.ttc", None),
    ("Helvetica.ttc", None),
    ("SFNS.ttf", None),
]


@dataclass
class SyntheConfig:
    """Parameters governing a single 16:9 RGBA synthé render."""

    template_id: str = "reportage"
    width: int = 1920
    height: int = 1080
    line1_text: str = "GABON"
    line1_font_size: int = 66
    line1_bg_color: str = ACCENT
    line2_text: str = "17 % DES JEUNES NI EN EMPLOI, NI EN ÉTUDES, NI EN FORMATION EN 2024"
    line2_font_size: int = 51
    auto_shrink_font: bool = True
    uppercase: bool = True


@dataclass(frozen=True)
class RenderResult:
    """Rendered RGBA image together with effective canonical 1080p font sizes."""

    image: Image.Image
    effective_line1_size: int
    effective_line2_size: int


def _font_search_dirs() -> list[str]:
    dirs = [
        resource_path(os.path.join("assets", "fonts")),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
        "/System/Library/Fonts/Supplemental",
        "/System/Library/Fonts",
        "/Library/Fonts",
        os.path.expanduser("~/Library/Fonts"),
    ]
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        dirs.append(os.path.join(local_appdata, "Microsoft", "Windows", "Fonts"))
    return [d for d in dirs if os.path.isdir(d)]


def _load_font_with_variation(
    candidates: Iterable[tuple[str, str | None]],
    size: float,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load the first available condensed TrueType/OpenType font with optional variation."""
    px = max(8, int(round(size)))
    search_dirs = _font_search_dirs()
    for name, variation in candidates:
        for directory in search_dirs:
            full_path = os.path.join(directory, name)
            if not os.path.isfile(full_path):
                continue
            try:
                font = ImageFont.truetype(full_path, size=px)
                if variation:
                    try:
                        font.set_variation_by_name(variation)
                    except Exception:
                        continue
                return font
            except OSError:
                continue
        if not variation:
            try:
                return ImageFont.truetype(name, size=px)
            except OSError:
                continue
    return ImageFont.load_default()


def _load_condensed_font(kind: str, size: float) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if kind == "line1":
        return _load_font_with_variation(_LINE1_FONT_CANDIDATES, size)
    if kind == "micro_bar":
        return _load_font_with_variation(_MICRO_BAR_FONT_CANDIDATES, size)
    return _load_font_with_variation(_LINE2_FONT_CANDIDATES, size)


@lru_cache(maxsize=2)
def _load_trimmed_logo(relative_asset: str) -> Image.Image | None:
    path = resource_path(relative_asset)
    if not os.path.isfile(path):
        return None
    with Image.open(path) as raw:
        rgba = raw.convert("RGBA")
        bbox = rgba.getbbox()
        return rgba.crop(bbox) if bbox else rgba.copy()


def _parse_hex_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    if len(cleaned) != 6:
        cleaned = "0E8A68"
    try:
        r = int(cleaned[0:2], 16)
        g = int(cleaned[2:4], 16)
        b = int(cleaned[4:6], 16)
    except ValueError:
        r, g, b = 14, 138, 104
    return (r, g, b, alpha)


def _measure_text_width(font: ImageFont.FreeTypeFont | ImageFont.ImageFont, text: str) -> int:
    if not text:
        return 0
    bbox = font.getbbox(text)
    return max(0, int(round(bbox[2] - bbox[0])))


def _cap_height_metrics(font: ImageFont.FreeTypeFont | ImageFont.ImageFont) -> tuple[int, int]:
    """Return (top_offset, cap_height) using unaccented capitals so accents stay optically aligned."""
    bbox = font.getbbox("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
    top = bbox[1]
    height = max(1, bbox[3] - bbox[1])
    return top, height


def _fit_single_line_text(
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> str:
    """Ensure single-line text never overflows max_width."""
    if not text or _measure_text_width(font, text) <= max_width:
        return text
    ellipsis = "…"
    trimmed = text
    while len(trimmed) > 1 and _measure_text_width(font, trimmed + ellipsis) > max_width:
        trimmed = trimmed[:-1].rstrip()
    return (trimmed + ellipsis) if trimmed else text[:1]


def _render_micro_trottoir(cfg: SyntheConfig) -> RenderResult:
    """Render the Micro Trottoir 16:9 RGBA overlay (official logo + fixed emerald question bar)."""
    width = max(320, int(cfg.width))
    height = max(180, int(cfg.height))
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    scale = width / 1920.0

    # --- Fixed Green Question Bar ---
    bx1 = int(round(width * 0.1846))
    bx2 = int(round(width * 0.8000))
    by1 = int(round(height * 0.8594))
    by2 = int(round(height * 0.9444))
    bar_w = max(80, bx2 - bx1)
    bar_h = max(24, by2 - by1)

    pad_x = int(round(18 * scale))
    max_text_w = max(40, bar_w - 2 * pad_x)
    max_text_h = max(12, bar_h - int(round(16 * scale)))

    raw_line2 = " ".join(cfg.line2_text.split())
    question_text = raw_line2.upper() if cfg.uppercase else raw_line2

    eff2_size = max(MIN_LINE2_FONT_SIZE, int(cfg.line2_font_size))
    font2 = _load_condensed_font("micro_bar", eff2_size * scale)
    if question_text:
        if cfg.auto_shrink_font:
            while eff2_size > MIN_LINE2_FONT_SIZE:
                _, cap_h2 = _cap_height_metrics(font2)
                if _measure_text_width(font2, question_text) <= max_text_w and cap_h2 <= max_text_h:
                    break
                eff2_size -= 1
                font2 = _load_condensed_font("micro_bar", eff2_size * scale)
        fitted_question = _fit_single_line_text(question_text, font2, max_text_w)
    else:
        fitted_question = ""

    # --- Composite Official Micro Trottoir Logo (bottom-left) ---
    logo_src = _load_trimmed_logo(os.path.join("assets", "micro_trottoir_logo.png"))
    if logo_src is not None:
        logo_w = max(40, int(round(width * 0.140)))
        aspect = logo_src.width / max(1, logo_src.height)
        logo_h = max(30, int(round(logo_w / aspect)))
        logo_resized = logo_src.resize((logo_w, logo_h), Image.Resampling.LANCZOS)

        lx1 = int(round(width * 0.032))
        ly2 = int(round(height * 0.946))
        ly1 = ly2 - logo_h

        # Soft dark drop shadow for legibility over outdoor broadcast footage
        alpha_mask = logo_resized.getchannel("A")
        shadow_alpha = alpha_mask.point(lambda a: int(a * 0.42))
        shadow_img = Image.new("RGBA", (logo_w, logo_h), (0, 0, 0, 0))
        shadow_img.putalpha(shadow_alpha)
        blur_pad = max(4, int(round(10 * scale)))
        shadow_layer = Image.new("RGBA", (logo_w + 2 * blur_pad, logo_h + 2 * blur_pad), (0, 0, 0, 0))
        shadow_layer.paste(shadow_img, (blur_pad, blur_pad))
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=max(1.0, 3.5 * scale)))

        off_x = int(round(2 * scale))
        off_y = int(round(3 * scale))
        canvas.alpha_composite(shadow_layer, (max(0, lx1 - blur_pad + off_x), max(0, ly1 - blur_pad + off_y)))
        canvas.alpha_composite(logo_resized, (lx1, ly1))

    # --- Draw Fixed Emerald Question Bar + Centered Question Text ---
    bar_fill = _parse_hex_rgba(cfg.line1_bg_color, alpha=255)
    draw.rectangle((bx1, by1, bx2, by2), fill=bar_fill)

    if fitted_question:
        top_ref, cap_h = _cap_height_metrics(font2)
        bbox = font2.getbbox(fitted_question)
        text_w = max(0, bbox[2] - bbox[0])
        text_x = int(round(bx1 + (bar_w - text_w) / 2.0 - bbox[0]))
        text_y = int(round((by1 + by2) / 2.0 - (cap_h / 2.0) - top_ref))
        draw.text((text_x, text_y), fitted_question, font=font2, fill=(255, 255, 255, 255))

    return RenderResult(
        image=canvas,
        effective_line1_size=int(cfg.line1_font_size),
        effective_line2_size=eff2_size,
    )


@lru_cache(maxsize=2)
def _load_clean_grand_reportage_logo() -> Image.Image | None:
    """Load the Le Grand Reportage badge trimmed of its thin outer white capture margin."""
    path = resource_path(os.path.join("assets", "grand_reportage_logo.png"))
    if not os.path.isfile(path):
        return None
    with Image.open(path) as raw:
        rgba = raw.convert("RGBA")
        if rgba.width > 16 and rgba.height > 16:
            return rgba.crop((5, 5, rgba.width - 5, rgba.height - 5))
        return rgba.copy()


def _render_grand_reportage(cfg: SyntheConfig) -> RenderResult:
    """Render the Le Grand Reportage 16:9 RGBA overlay (left badge + right L-synthé)."""
    width = max(320, int(cfg.width))
    height = max(180, int(cfg.height))
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    scale = width / 1920.0

    y_top = int(round(height * 0.8255))
    y_bottom = int(round(height * 0.9323))
    total_h = max(36, y_bottom - y_top)
    bar_h = total_h // 2

    # --- Left Logo Badge ("LE GRAND REPORTAGE") ---
    logo_src = _load_clean_grand_reportage_logo()
    if logo_src is not None:
        logo_h = total_h
        logo_w = max(30, int(round(logo_h * (logo_src.width / max(1, logo_src.height)))))
        logo_resized = logo_src.resize((logo_w, logo_h), Image.Resampling.LANCZOS)
        lx1 = int(round(width * 0.0308))
        canvas.alpha_composite(logo_resized, (lx1, y_top))

    # --- Right L-Shaped Green Label + Fixed Black Bar ---
    gx1 = int(round(width * 0.1525))
    bx1 = int(round(width * 0.1686))
    bx2 = int(round(width * 0.7200))
    by1 = y_bottom - bar_h
    by2 = y_bottom
    gy1 = y_top
    gy2 = y_bottom

    min_green_w = int(round(width * 0.100))
    max_green_w = max(min_green_w, bx2 - gx1)

    pad1_left = bx1 - gx1
    pad1_right = int(round(36 * scale))
    pad2_left = int(round(14 * scale))
    pad2_right = int(round(20 * scale))

    max_text1_w = max(40, max_green_w - pad1_left - pad1_right)
    max_text2_w = max(40, (bx2 - bx1) - pad2_left - pad2_right)
    max_top_h = max(12, (by1 - gy1) - int(round(10 * scale)))
    max_bot_h = max(12, bar_h - int(round(10 * scale)))

    raw_line1 = " ".join(cfg.line1_text.split())
    raw_line2 = " ".join(cfg.line2_text.split())
    line1_text = raw_line1.upper() if cfg.uppercase else raw_line1
    line2_text = raw_line2.upper() if cfg.uppercase else raw_line2

    eff1_size = max(MIN_LINE1_FONT_SIZE, int(cfg.line1_font_size))
    font1 = _load_condensed_font("line1", eff1_size * scale)
    if line1_text:
        while eff1_size > MIN_LINE1_FONT_SIZE:
            _, cap_h1 = _cap_height_metrics(font1)
            if _measure_text_width(font1, line1_text) <= max_text1_w and cap_h1 <= max_top_h:
                break
            eff1_size -= 1
            font1 = _load_condensed_font("line1", eff1_size * scale)
        fitted_line1 = _fit_single_line_text(line1_text, font1, max_text1_w)
        line1_w = _measure_text_width(font1, fitted_line1)
    else:
        fitted_line1 = ""
        line1_w = 0

    green_w = max(min_green_w, line1_w + pad1_left + pad1_right)
    green_w = min(max_green_w, green_w)
    gx2 = gx1 + green_w

    eff2_size = max(MIN_LINE2_FONT_SIZE, int(cfg.line2_font_size))
    font2 = _load_condensed_font("line2", eff2_size * scale)
    if line2_text:
        if cfg.auto_shrink_font:
            while eff2_size > MIN_LINE2_FONT_SIZE:
                _, cap_h2 = _cap_height_metrics(font2)
                if _measure_text_width(font2, line2_text) <= max_text2_w and cap_h2 <= max_bot_h:
                    break
                eff2_size -= 1
                font2 = _load_condensed_font("line2", eff2_size * scale)
        fitted_line2 = _fit_single_line_text(line2_text, font2, max_text2_w)
    else:
        fitted_line2 = ""

    fill1 = _parse_hex_rgba(cfg.line1_bg_color, alpha=255)
    draw.rectangle((gx1, gy1, gx2, gy2), fill=fill1)
    if fitted_line1:
        top1_ref, cap1_h = _cap_height_metrics(font1)
        bbox1 = font1.getbbox(fitted_line1)
        text1_x = gx1 + pad1_left - bbox1[0]
        text1_y = int(round((gy1 + by1) / 2.0 - (cap1_h / 2.0) - top1_ref))
        draw.text((text1_x, text1_y), fitted_line1, font=font1, fill=(255, 255, 255, 255))

    fill2 = _parse_hex_rgba(SYNTHE_BLACK, alpha=255)
    draw.rectangle((bx1, by1, bx2, by2), fill=fill2)
    if fitted_line2:
        top2_ref, cap2_h = _cap_height_metrics(font2)
        bbox2 = font2.getbbox(fitted_line2)
        text2_x = bx1 + pad2_left - bbox2[0]
        text2_y = int(round((by1 + by2) / 2.0 - (cap2_h / 2.0) - top2_ref))
        draw.text((text2_x, text2_y), fitted_line2, font=font2, fill=(255, 255, 255, 255))

    return RenderResult(
        image=canvas,
        effective_line1_size=eff1_size,
        effective_line2_size=eff2_size,
    )


def render_synthe_with_meta(cfg: SyntheConfig) -> RenderResult:
    """Render the Gabon Media Time 16:9 RGBA synthé matching the selected template."""
    tpl = SYNTHE_TEMPLATES.get(cfg.template_id)
    layout = tpl.layout if tpl else cfg.template_id
    if layout == "micro_trottoir":
        return _render_micro_trottoir(cfg)
    if layout == "grand_reportage":
        return _render_grand_reportage(cfg)

    width = max(320, int(cfg.width))
    height = max(180, int(cfg.height))
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    scale = width / 1920.0

    # --- Fixed Broadcast Geometry (measured from Photoshop reference) ---
    y_bottom = int(round(height * 0.910))
    bar_h = int(round(height * 0.085))

    bx1 = int(round(width * 0.0830))
    bx2 = int(round(width * 0.9290))
    by1 = y_bottom - bar_h
    by2 = y_bottom

    gx1 = int(round(width * 0.0585))
    gy1 = by1 - bar_h
    gy2 = y_bottom

    min_green_w = int(round(width * 0.100))
    max_green_w = max(min_green_w, bx2 - gx1)

    pad1_left = bx1 - gx1
    pad1_right = int(round(42 * scale))
    pad2_left = int(round(17 * scale))
    pad2_right = int(round(24 * scale))

    max_text1_w = max(40, max_green_w - pad1_left - pad1_right)
    max_text2_w = max(40, (bx2 - bx1) - pad2_left - pad2_right)
    max_text_h = max(12, bar_h - int(round(16 * scale)))

    raw_line1 = " ".join(cfg.line1_text.split())
    raw_line2 = " ".join(cfg.line2_text.split())
    line1_text = raw_line1.upper() if cfg.uppercase else raw_line1
    line2_text = raw_line2.upper() if cfg.uppercase else raw_line2

    # --- Fit Line 1 (auto-shrink down to MIN_LINE1_FONT_SIZE if exceeding max_green_w) ---
    eff1_size = max(MIN_LINE1_FONT_SIZE, int(cfg.line1_font_size))
    font1 = _load_condensed_font("line1", eff1_size * scale)
    if line1_text:
        while eff1_size > MIN_LINE1_FONT_SIZE:
            _, cap_h1 = _cap_height_metrics(font1)
            if _measure_text_width(font1, line1_text) <= max_text1_w and cap_h1 <= max_text_h:
                break
            eff1_size -= 1
            font1 = _load_condensed_font("line1", eff1_size * scale)
        fitted_line1 = _fit_single_line_text(line1_text, font1, max_text1_w)
        line1_w = _measure_text_width(font1, fitted_line1)
    else:
        fitted_line1 = ""
        line1_w = 0

    green_w = max(min_green_w, line1_w + pad1_left + pad1_right)
    green_w = min(max_green_w, green_w)
    gx2 = gx1 + green_w

    # --- Fit Line 2 (single line inside fixed black bar, auto-shrinking down to 18 px) ---
    eff2_size = max(MIN_LINE2_FONT_SIZE, int(cfg.line2_font_size))
    font2 = _load_condensed_font("line2", eff2_size * scale)
    if line2_text:
        if cfg.auto_shrink_font:
            while eff2_size > MIN_LINE2_FONT_SIZE:
                _, cap_h2 = _cap_height_metrics(font2)
                if _measure_text_width(font2, line2_text) <= max_text2_w and cap_h2 <= max_text_h:
                    break
                eff2_size -= 1
                font2 = _load_condensed_font("line2", eff2_size * scale)
        fitted_line2 = _fit_single_line_text(line2_text, font2, max_text2_w)
    else:
        fitted_line2 = ""

    # --- Draw Layer 1: Top/Left Emerald Backing + Line 1 Text ---
    fill1 = _parse_hex_rgba(cfg.line1_bg_color, alpha=255)
    draw.rectangle((gx1, gy1, gx2, gy2), fill=fill1)

    if fitted_line1:
        top1_ref, cap1_h = _cap_height_metrics(font1)
        bbox1 = font1.getbbox(fitted_line1)
        text1_x = gx1 + pad1_left - bbox1[0]
        visible_center1_y = (gy1 + by1) / 2.0
        text1_y = int(round(visible_center1_y - (cap1_h / 2.0) - top1_ref))
        draw.text((text1_x, text1_y), fitted_line1, font=font1, fill=(255, 255, 255, 255))

    # --- Draw Layer 2: Fixed-Width Black Bar Overlapping Bottom-Right + Line 2 Text ---
    fill2 = _parse_hex_rgba(SYNTHE_BLACK, alpha=255)
    draw.rectangle((bx1, by1, bx2, by2), fill=fill2)

    if fitted_line2:
        top2_ref, cap2_h = _cap_height_metrics(font2)
        bbox2 = font2.getbbox(fitted_line2)
        text2_x = bx1 + pad2_left - bbox2[0]
        center2_y = (by1 + by2) / 2.0
        text2_y = int(round(center2_y - (cap2_h / 2.0) - top2_ref))
        draw.text((text2_x, text2_y), fitted_line2, font=font2, fill=(255, 255, 255, 255))

    return RenderResult(
        image=canvas,
        effective_line1_size=eff1_size,
        effective_line2_size=eff2_size,
    )


def render_synthe(cfg: SyntheConfig) -> Image.Image:
    """Render the Gabon Media Time 16:9 transparent RGBA synthé image."""
    return render_synthe_with_meta(cfg).image


def build_export_filename(line1: str, width: int, height: int, template_id: str = "") -> str:
    """Create a clean timestamped PNG filename from the synthé label and resolution."""
    if template_id == "micro_trottoir":
        base = "MICRO_TROTTOIR"
    elif template_id == "grand_reportage":
        base = f"GRAND_REPORTAGE_{line1 or ''}".strip("_")
    else:
        base = line1 or "SYNTHE"
    slug = re.sub(r"[^A-Za-z0-9]+", "_", base.strip().upper()).strip("_")
    slug = slug[:28] or "SYNTHE"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"GMT_Synthe_{slug}_{width}x{height}_{stamp}.png"
