"""Full-resolution guest photo compositor and dynamic PNG frame manager for GMT Studio."""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont, ImageOps

for _pil_plugin in (
    "PIL.JpegImagePlugin",
    "PIL.PngImagePlugin",
    "PIL.WebPImagePlugin",
    "PIL.BmpImagePlugin",
    "PIL.GifImagePlugin",
    "PIL.TiffImagePlugin",
    "PIL.AvifImagePlugin",
):
    try:
        __import__(_pil_plugin)
    except Exception:
        pass

from core.theme import ACCENT, BG_DARK, resource_path, user_app_data_dir

DEFAULT_FRAME_FILENAME = "Habillage_Vovo.png"
CANAPE_ROUGE_FRAME_FILENAME = "Habillage_Canape_Rouge.png"
INTERVIEW_EXCLUSIVE_FRAME_FILENAME = "Habillage_Interview_Exclusive.png"
BUILTIN_FRAME_FILENAMES = frozenset({
    DEFAULT_FRAME_FILENAME.lower(),
    CANAPE_ROUGE_FRAME_FILENAME.lower(),
    INTERVIEW_EXCLUSIVE_FRAME_FILENAME.lower(),
})
DEFAULT_FRAME_WIDTH = 1694
DEFAULT_FRAME_HEIGHT = 1284


@dataclass
class PhotoFrameConfig:
    """Parameters governing a full-resolution guest photo frame composition."""

    frame_path: str
    photo_path: str | None = None
    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0


def bundled_cadres_dir() -> str:
    """Return the read-only bundled assets/cadres directory."""
    return resource_path(os.path.join("assets", "cadres"))


def _mac_bundle_cadres_dir() -> str | None:
    """Return the macOS .app Resources/assets/cadres path when running frozen on darwin."""
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        return os.path.normpath(
            os.path.join(os.path.dirname(sys.executable), "..", "Resources", "assets", "cadres")
        )
    return None


def user_cadres_dir() -> str:
    """Return the writable directory where custom user frames are stored."""
    if getattr(sys, "frozen", False):
        return os.path.join(user_app_data_dir(), "cadres")
    return bundled_cadres_dir()


def _candidate_cadres_dirs() -> list[str]:
    dirs: list[str] = [user_cadres_dir()]
    if getattr(sys, "frozen", False):
        mac_cadres = _mac_bundle_cadres_dir()
        if mac_cadres:
            dirs.append(mac_cadres)
        exe_cadres = os.path.join(os.path.dirname(sys.executable), "assets", "cadres")
        dirs.append(exe_cadres)
    dirs.append(bundled_cadres_dir())

    seen: set[str] = set()
    unique: list[str] = []
    for d in dirs:
        norm = os.path.normcase(os.path.abspath(d))
        if norm not in seen:
            seen.add(norm)
            unique.append(d)
    return unique


def _platform_font_search_dirs() -> list[str]:
    dirs = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
        "/System/Library/Fonts/Supplemental",
        "/System/Library/Fonts",
        "/Library/Fonts",
        os.path.expanduser("~/Library/Fonts"),
    ]
    return [d for d in dirs if d and os.path.isdir(d)]


def _load_vovo_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    search_dirs = _platform_font_search_dirs()
    for fname in (
        "Poppins-Bold.ttf",
        "arialbd.ttf",
        "segoeuib.ttf",
        "bahnschrift.ttf",
        "calibrib.ttf",
        "Arial Bold.ttf",
        "HelveticaNeue.ttc",
        "Arial.ttf",
        "Helvetica.ttc",
        "SFNS.ttf",
    ):
        for d in search_dirs:
            candidate = os.path.join(d, fname)
            if os.path.isfile(candidate):
                try:
                    return ImageFont.truetype(candidate, size=size)
                except OSError:
                    continue
    return ImageFont.load_default()


def _load_geometric_font(
    size: int,
    bold: bool = False,
    weight: str | None = None,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    search_dirs = _platform_font_search_dirs()
    resolved_weight = weight or ("bold" if bold else "regular")
    if resolved_weight == "bold":
        names = (
            "Century Gothic Bold.ttf",
            "Poppins-SemiBold.ttf",
            "Poppins-Bold.ttf",
            "segoeuib.ttf",
            "arialbd.ttf",
            "Arial Bold.ttf",
            "HelveticaNeue.ttc",
            "Helvetica.ttc",
            "SFNS.ttf",
        )
    elif resolved_weight == "medium":
        names = (
            "Poppins-Medium.ttf",
            "Poppins-SemiBold.ttf",
            "segoeuib.ttf",
            "segoeui.ttf",
            "HelveticaNeue.ttc",
            "Arial.ttf",
            "Helvetica.ttc",
            "SFNS.ttf",
        )
    else:
        names = (
            "Poppins-Regular.ttf",
            "segoeui.ttf",
            "arial.ttf",
            "Arial.ttf",
            "HelveticaNeue.ttc",
            "Helvetica.ttc",
            "SFNS.ttf",
        )

    for fname in names:
        for d in search_dirs:
            candidate = os.path.join(d, fname)
            if os.path.isfile(candidate):
                try:
                    return ImageFont.truetype(candidate, size=size)
                except OSError:
                    continue
    return ImageFont.load_default()


def _create_vovo_emblem(target_w: int, target_h: int) -> Image.Image:
    """Render the tilted emerald smartphone + black hand VôVô emblem at 2x supersampling."""
    ss = 2
    cw, ch = 520 * ss, 520 * ss
    emblem = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    emerald = (14, 138, 104, 255)
    black = (8, 8, 8, 255)

    # Phone centered horizontally/vertically before rotation
    pw, ph = 290 * ss, 166 * ss
    px1 = (cw - pw) // 2 - 12 * ss
    py1 = (ch - ph) // 2 + 8 * ss
    px2 = px1 + pw
    py2 = py1 + ph

    # Sleek tapered black palm + thumb hugging top-right/right edge without bulky bottom bulge
    hand = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    hdraw = ImageDraw.Draw(hand)
    hdraw.ellipse((px1 + 132 * ss, py1 - 24 * ss, px2 + 34 * ss, py2 + 12 * ss), fill=black)
    # Carve inner oval and left side so palm tapers smoothly at bottom-right
    hdraw.ellipse((px1 + 92 * ss, py1 + 10 * ss, px2 - 8 * ss, py2 - 4 * ss), fill=(0, 0, 0, 0))
    hdraw.rectangle((0, 0, px1 + 165 * ss, ch), fill=(0, 0, 0, 0))
    hdraw.rectangle((0, py2 - 2 * ss, px2 - 18 * ss, ch), fill=(0, 0, 0, 0))
    # Rounded thumb extending along upper bezel
    hdraw.rounded_rectangle(
        (px1 + 122 * ss, py1 - 26 * ss, px1 + 232 * ss, py1 - 4 * ss),
        radius=11 * ss,
        fill=black,
    )
    # Crisp transparent separation gap between black hand and emerald phone
    hdraw.rounded_rectangle(
        (px1 - 7 * ss, py1 - 7 * ss, px2 + 7 * ss, py2 + 7 * ss),
        radius=28 * ss,
        fill=(0, 0, 0, 0),
    )

    # 4 black rounded fingertips along the lower edge, clearly separated by transparent gap
    for idx in range(4):
        fx = px1 + (28 + idx * 44) * ss
        fy = py2 + 4 * ss
        hdraw.rounded_rectangle(
            (fx, fy, fx + 36 * ss, fy + 24 * ss),
            radius=12 * ss,
            fill=black,
        )

    emblem = Image.alpha_composite(emblem, hand)
    draw = ImageDraw.Draw(emblem)

    # Green outer phone body
    draw.rounded_rectangle((px1, py1, px2, py2), radius=24 * ss, fill=emerald)
    # Cutout transparent screen interior so background photo remains visible through screen
    sx1, sy1 = px1 + 32 * ss, py1 + 16 * ss
    sx2, sy2 = px2 - 36 * ss, py2 - 16 * ss
    draw.rounded_rectangle((sx1, sy1, sx2, sy2), radius=10 * ss, fill=(0, 0, 0, 0))

    # Left speaker notch & camera dot (transparent cutouts on green bezel)
    draw.rounded_rectangle(
        (px1 + 12 * ss, (py1 + py2) // 2 - 18 * ss, px1 + 19 * ss, (py1 + py2) // 2 + 18 * ss),
        radius=3 * ss,
        fill=(0, 0, 0, 0),
    )
    draw.ellipse((px1 + 11 * ss, py1 + 22 * ss, px1 + 20 * ss, py1 + 31 * ss), fill=(0, 0, 0, 0))

    # Right home button cutout
    draw.rounded_rectangle(
        (px2 - 25 * ss, (py1 + py2) // 2 - 11 * ss, px2 - 11 * ss, (py1 + py2) // 2 + 11 * ss),
        radius=4 * ss,
        fill=(0, 0, 0, 0),
    )

    # Bold, larger "VÔVÔ" title centered inside the transparent screen
    font = _load_vovo_font(74 * ss)
    label = "VÔVÔ"
    bbox = font.getbbox(label)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (sx1 + sx2) / 2.0 - tw / 2.0 - bbox[0]
    ty = (sy1 + sy2) / 2.0 - th / 2.0 - bbox[1]
    draw.text((int(round(tx)), int(round(ty))), label, font=font, fill=emerald)

    rotated = emblem.rotate(-44, resample=Image.Resampling.BICUBIC, expand=True)
    ebbox = rotated.getbbox()
    if ebbox:
        rotated = rotated.crop(ebbox)
    return rotated.resize((target_w, target_h), Image.Resampling.LANCZOS)


def generate_default_vovo_frame(output_path: str) -> str:
    """Generate the default VôVô emerald rectangular frame with bottom-right notch."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    w, h = DEFAULT_FRAME_WIDTH, DEFAULT_FRAME_HEIGHT
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    emerald = (14, 138, 104, 255)  # #0E8A68

    lx1, lx2 = 128, 144
    rx1, rx2 = 1552, 1568
    ty1, ty2 = 104, 120
    by1, by2 = 1160, 1176

    right_notch_y = 1044
    bottom_notch_x = 1324

    # Left vertical bar
    draw.rectangle((lx1, ty1, lx2, by2), fill=emerald)
    # Top horizontal bar
    draw.rectangle((lx1, ty1, rx2, ty2), fill=emerald)
    # Right vertical bar (stops above bottom-right VôVô notch)
    draw.rectangle((rx1, ty1, rx2, right_notch_y), fill=emerald)
    # Bottom horizontal bar (stops left of bottom-right VôVô notch)
    draw.rectangle((lx1, by1, bottom_notch_x, by2), fill=emerald)

    official_vovo_path = resource_path(os.path.join("assets", "vovo_logo.png"))
    if os.path.isfile(official_vovo_path):
        with Image.open(official_vovo_path) as raw_logo:
            rgba_logo = raw_logo.convert("RGBA")
            lbb = rgba_logo.getbbox()
            if lbb:
                rgba_logo = rgba_logo.crop(lbb)
            target_w = 278
            target_h = max(24, int(round(target_w * rgba_logo.height / max(1, rgba_logo.width))))
            emblem = rgba_logo.resize((target_w, target_h), Image.Resampling.LANCZOS)
    else:
        emblem = _create_vovo_emblem(262, 232)

    canvas.alpha_composite(emblem, (1342, 1022))

    canvas.save(output_path, format="PNG", optimize=True)
    return output_path


def _create_canape_rouge_logo(scale: float = 0.78) -> tuple[Image.Image, int, int]:
    """Render LE CANAPÉ ROUGE emblem at 2x and return (image, arch_cx, arch_top_y)."""
    ss = 2
    cw, ch = 400 * ss, 260 * ss
    logo = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    draw = ImageDraw.Draw(logo)

    charcoal = (62, 53, 50, 255)
    red_main = (224, 24, 40, 255)
    red_dark = (172, 16, 32, 255)
    white = (255, 255, 255, 255)

    # Dark charcoal banner + semicircular arch centered at arch_cx
    arch_cx = 236 * ss
    bx1, bx2 = arch_cx - 122 * ss, arch_cx + 122 * ss
    by1, by2 = 88 * ss, 146 * ss
    arch_r = 36 * ss
    arch_top_y = by1 - arch_r

    draw.ellipse(
        (arch_cx - arch_r, by1 - arch_r, arch_cx + arch_r, by1 + arch_r),
        fill=charcoal,
    )
    draw.rectangle((bx1, by1, bx2, by2), fill=charcoal)

    # "LE" inside arch
    font_le = _load_geometric_font(23 * ss, weight="bold")
    le_bb = font_le.getbbox("LE")
    le_x = arch_cx - (le_bb[2] - le_bb[0]) / 2.0 - le_bb[0]
    le_y = (by1 - arch_r * 0.44) - (le_bb[3] - le_bb[1]) / 2.0 - le_bb[1]
    draw.text((int(round(le_x)), int(round(le_y))), "LE", font=font_le, fill=white)

    # "CANAPÉ" inside dark banner
    font_canape = _load_geometric_font(50 * ss, weight="medium")
    canape_txt = "CANAPÉ"
    cbb = font_canape.getbbox(canape_txt)
    cw_txt = cbb[2] - cbb[0]
    ch_txt = cbb[3] - cbb[1]
    cx = arch_cx - cw_txt / 2.0 - cbb[0]
    cy = (by1 + by2) / 2.0 - ch_txt / 2.0 - cbb[1] + 2 * ss
    draw.text((int(round(cx)), int(round(cy))), canape_txt, font=font_canape, fill=white)

    # Spaced vivid red "ROUGE" directly below banner, centered on arch_cx
    font_rouge = _load_geometric_font(48 * ss, weight="medium")
    letters = list("ROUGE")
    widths = [font_rouge.getbbox(ch_)[2] - font_rouge.getbbox(ch_)[0] for ch_ in letters]
    spacing = 12 * ss
    total_rw = sum(widths) + spacing * (len(letters) - 1)
    rx_cursor = arch_cx - total_rw / 2.0
    ry_top = by2 + 12 * ss
    ref_bb = font_rouge.getbbox("ROUGE")
    for ch_, w_ in zip(letters, widths):
        lbb = font_rouge.getbbox(ch_)
        draw.text((int(round(rx_cursor - lbb[0])), int(round(ry_top - ref_bb[1]))), ch_, font=font_rouge, fill=red_main)
        rx_cursor += w_ + spacing

    # Short thin red underline bar centered below ROUGE
    line_y = ry_top + (ref_bb[3] - ref_bb[1]) + 15 * ss
    draw.rectangle((arch_cx - 22 * ss, line_y, arch_cx + 22 * ss, line_y + 3 * ss), fill=red_main)

    # Stylized tilted 3-seat red sofa perched on top-left corner of dark banner
    sofa = Image.new("RGBA", (150 * ss, 88 * ss), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sofa)
    red_bright = (232, 38, 56, 255)
    red_seam = (152, 14, 28, 255)
    sd.rounded_rectangle((22 * ss, 18 * ss, 128 * ss, 46 * ss), radius=8 * ss, fill=red_dark)
    for idx in range(3):
        cx1 = (27 + idx * 33) * ss
        sd.rounded_rectangle((cx1, 21 * ss, cx1 + 30 * ss, 43 * ss), radius=5 * ss, fill=red_bright)
        if idx < 2:
            sd.line((cx1 + 31 * ss, 22 * ss, cx1 + 31 * ss, 42 * ss), fill=red_seam, width=2 * ss)
    for idx in range(3):
        sx1 = (27 + idx * 33) * ss
        sd.rounded_rectangle((sx1, 44 * ss, sx1 + 30 * ss, 58 * ss), radius=4 * ss, fill=red_main)
    sd.rounded_rectangle((14 * ss, 34 * ss, 27 * ss, 62 * ss), radius=6 * ss, fill=red_bright)
    sd.rounded_rectangle((123 * ss, 34 * ss, 136 * ss, 62 * ss), radius=6 * ss, fill=red_bright)
    sd.rounded_rectangle((22 * ss, 56 * ss, 128 * ss, 65 * ss), radius=4 * ss, fill=red_dark)
    sd.rectangle((28 * ss, 64 * ss, 35 * ss, 71 * ss), fill=red_seam)
    sd.rectangle((115 * ss, 64 * ss, 122 * ss, 71 * ss), fill=red_seam)

    sofa_rot = sofa.rotate(38, resample=Image.Resampling.BICUBIC, expand=True)
    logo.alpha_composite(sofa_rot, (bx1 - 72 * ss, by1 - 62 * ss))

    lbb = logo.getbbox()
    if lbb:
        logo = logo.crop(lbb)
        anchor_x = arch_cx - lbb[0]
        anchor_top_y = arch_top_y - lbb[1]
    else:
        anchor_x = arch_cx
        anchor_top_y = arch_top_y

    factor = scale / ss
    out_w = max(1, int(round(logo.width * factor)))
    out_h = max(1, int(round(logo.height * factor)))
    resized = logo.resize((out_w, out_h), Image.Resampling.LANCZOS)
    return resized, int(round(anchor_x * factor)), int(round(anchor_top_y * factor))


def generate_default_canape_rouge_frame(output_path: str) -> str:
    """Generate the crimson Canapé Rouge rectangular frame with bottom-right notch."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    w, h = DEFAULT_FRAME_WIDTH, DEFAULT_FRAME_HEIGHT
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    crimson = (157, 8, 8, 255)  # #9D0808

    lx1, lx2 = 128, 144
    rx1, rx2 = 1552, 1568
    ty1, ty2 = 104, 120
    by1, by2 = 1160, 1176

    right_notch_y = 1086
    bottom_notch_x = 1404

    draw.rectangle((lx1, ty1, lx2, by2), fill=crimson)
    draw.rectangle((lx1, ty1, rx2, ty2), fill=crimson)
    draw.rectangle((rx1, ty1, rx2, right_notch_y), fill=crimson)
    draw.rectangle((lx1, by1, bottom_notch_x, by2), fill=crimson)

    logo_path = resource_path(os.path.join("assets", "canape_rouge_logo.png"))
    if os.path.exists(logo_path):
        raw_logo = Image.open(logo_path).convert("RGBA")
        bbox = raw_logo.getbbox()
        if bbox:
            raw_logo = raw_logo.crop(bbox)
        target_w = 246
        target_h = max(1, int(round(raw_logo.height * (target_w / raw_logo.width))))
        logo = raw_logo.resize((target_w, target_h), Image.Resampling.LANCZOS)
        anchor_x = int(round(target_w * 0.5371))
        arch_top_offset = int(round(target_h * 0.1087))
    else:
        logo, anchor_x, arch_top_offset = _create_canape_rouge_logo(scale=0.78)
    right_bar_center_x = (rx1 + rx2) // 2
    paste_x = right_bar_center_x - anchor_x
    paste_y = 1102 - arch_top_offset
    canvas.alpha_composite(logo, (paste_x, paste_y))

    canvas.save(output_path, format="PNG", optimize=True)
    return output_path


def _create_interview_exclusive_logo(target_w: int, target_h: int) -> Image.Image:
    """Render the white INTERVIEW / knocked-out EXCLUSIVE capsule + tilted mic at 2x."""
    ss = 2
    cw, ch = 420 * ss, 160 * ss
    logo = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    draw = ImageDraw.Draw(logo)

    white = (255, 255, 255, 255)

    # Top line: spaced bold white "INTERVIEW"
    font_top = _load_geometric_font(28 * ss, bold=True)
    top_letters = list("INTERVIEW")
    top_widths = [font_top.getbbox(ch_)[2] - font_top.getbbox(ch_)[0] for ch_ in top_letters]
    top_spacing = 6 * ss
    total_top_w = sum(top_widths) + top_spacing * (len(top_letters) - 1)

    pill_x1 = 104 * ss
    pill_x2 = pill_x1 + total_top_w + 40 * ss
    pill_y1 = 62 * ss
    pill_y2 = 114 * ss

    top_cursor = (pill_x1 + pill_x2) / 2.0 - total_top_w / 2.0
    top_ref = font_top.getbbox("INTERVIEW")
    top_y = 22 * ss
    for ch_, w_ in zip(top_letters, top_widths):
        bb = font_top.getbbox(ch_)
        draw.text((int(round(top_cursor - bb[0])), int(round(top_y - top_ref[1]))), ch_, font=font_top, fill=white)
        top_cursor += w_ + top_spacing

    # Bottom line: solid white pill with "EXCLUSIVE" knocked out to transparent alpha
    draw.rounded_rectangle((pill_x1, pill_y1, pill_x2, pill_y2), radius=26 * ss, fill=white)

    mask = Image.new("L", (cw, ch), 0)
    mdraw = ImageDraw.Draw(mask)
    font_bot = _load_geometric_font(30 * ss, bold=True)
    bot_txt = "EXCLUSIVE"
    bot_bb = font_bot.getbbox(bot_txt)
    bot_w = bot_bb[2] - bot_bb[0]
    bot_h = bot_bb[3] - bot_bb[1]
    bx = (pill_x1 + pill_x2) / 2.0 - bot_w / 2.0 - bot_bb[0]
    by = (pill_y1 + pill_y2) / 2.0 - bot_h / 2.0 - bot_bb[1]
    mdraw.text((int(round(bx)), int(round(by))), bot_txt, font=font_bot, fill=255)

    # Knock out pill alpha where EXCLUSIVE letters appear
    alpha = logo.getchannel("A")
    m_px = mask.load()
    a_px = alpha.load()
    for yy in range(pill_y1, pill_y2 + 1):
        for xx in range(pill_x1, pill_x2 + 1):
            if m_px[xx, yy] > 0:
                a_px[xx, yy] = max(0, a_px[xx, yy] - m_px[xx, yy])
    logo.putalpha(alpha)

    # Tilted white microphone accent on the left of the badge
    mic = Image.new("RGBA", (110 * ss, 110 * ss), (0, 0, 0, 0))
    md = ImageDraw.Draw(mic)
    # Tapered handle angled vertically before rotation
    md.polygon(
        [(46 * ss, 44 * ss), (64 * ss, 44 * ss), (60 * ss, 96 * ss), (50 * ss, 96 * ss)],
        fill=white,
    )
    # Round mic capsule head + subtle transparent grille slit
    md.ellipse((34 * ss, 10 * ss, 76 * ss, 52 * ss), fill=white)
    md.rectangle((34 * ss, 30 * ss, 76 * ss, 34 * ss), fill=(0, 0, 0, 0))
    mic_rot = mic.rotate(35, resample=Image.Resampling.BICUBIC, expand=True)
    mbb = mic_rot.getbbox()
    if mbb:
        mic_rot = mic_rot.crop(mbb)
    logo.alpha_composite(mic_rot, (26 * ss, 20 * ss))

    lbb = logo.getbbox()
    if lbb:
        logo = logo.crop(lbb)
    return logo.resize((target_w, target_h), Image.Resampling.LANCZOS)


def generate_default_interview_exclusive_frame(output_path: str) -> str:
    """Generate the white Interview Exclusive rectangular frame with bottom-right notch."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    w, h = DEFAULT_FRAME_WIDTH, DEFAULT_FRAME_HEIGHT
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    white = (255, 255, 255, 255)

    lx1, lx2 = 126, 146
    rx1, rx2 = 1548, 1568
    ty1, ty2 = 104, 122
    by1, by2 = 1158, 1178

    right_notch_y = 1094
    bottom_notch_x = 1340

    draw.rectangle((lx1, ty1, lx2, by2), fill=white)
    draw.rectangle((lx1, ty1, rx2, ty2), fill=white)
    draw.rectangle((rx1, ty1, rx2, right_notch_y), fill=white)
    draw.rectangle((lx1, by1, bottom_notch_x, by2), fill=white)

    official_logo_path = resource_path(os.path.join("assets", "interview_exclusive_logo.png"))
    if os.path.isfile(official_logo_path):
        with Image.open(official_logo_path) as raw_logo:
            rgba_logo = raw_logo.convert("RGBA")
            lbb = rgba_logo.getbbox()
            if lbb:
                rgba_logo = rgba_logo.crop(lbb)
            target_w = 328
            target_h = max(24, int(round(target_w * rgba_logo.height / max(1, rgba_logo.width))))
            logo = rgba_logo.resize((target_w, target_h), Image.Resampling.LANCZOS)
    else:
        logo = _create_interview_exclusive_logo(306, 126)

    canvas.alpha_composite(logo, (1348, 1108))

    canvas.save(output_path, format="PNG", optimize=True)
    return output_path


def ensure_default_frame() -> str:
    """Ensure built-in default frames (VôVô, Canapé Rouge, Interview Exclusive) exist."""
    defaults = [
        (DEFAULT_FRAME_FILENAME, generate_default_vovo_frame),
        (CANAPE_ROUGE_FRAME_FILENAME, generate_default_canape_rouge_frame),
        (INTERVIEW_EXCLUSIVE_FRAME_FILENAME, generate_default_interview_exclusive_frame),
    ]
    target_dir = user_cadres_dir()

    if getattr(sys, "frozen", False):
        bundled_sources = [bundled_cadres_dir()]
        mac_cadres = _mac_bundle_cadres_dir()
        if mac_cadres:
            bundled_sources.append(mac_cadres)
        bundled_sources.append(os.path.join(os.path.dirname(sys.executable), "assets", "cadres"))
        for fname, _ in defaults:
            dst = os.path.join(target_dir, fname)
            for src_dir in bundled_sources:
                src = os.path.join(src_dir, fname)
                if os.path.isfile(src):
                    if os.path.abspath(src) != os.path.abspath(dst):
                        try:
                            os.makedirs(target_dir, exist_ok=True)
                            shutil.copy2(src, dst)
                        except OSError:
                            pass
                    break

    existing_names: set[str] = set()
    first_found: str | None = None
    for directory in _candidate_cadres_dirs():
        if os.path.isdir(directory):
            for entry in sorted(os.listdir(directory)):
                if entry.lower().endswith(".png"):
                    existing_names.add(entry.lower())
                    if first_found is None:
                        first_found = os.path.join(directory, entry)

    for fname, generator in defaults:
        if fname.lower() not in existing_names:
            created = generator(os.path.join(target_dir, fname))
            if first_found is None:
                first_found = created

    return first_found or os.path.join(target_dir, DEFAULT_FRAME_FILENAME)


def _pretty_frame_name(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    return cleaned or stem


def list_available_frames() -> list[tuple[str, str]]:
    """Return sorted list of (display_name, full_path) for all PNG frames in cadres dirs."""
    ensure_default_frame()
    found_by_key: dict[str, tuple[str, str]] = {}

    bundled_first_dirs: list[str] = [bundled_cadres_dir()]
    if getattr(sys, "frozen", False):
        mac_cadres = _mac_bundle_cadres_dir()
        if mac_cadres:
            bundled_first_dirs.append(mac_cadres)
        bundled_first_dirs.append(os.path.join(os.path.dirname(sys.executable), "assets", "cadres"))
    bundled_first_dirs.append(user_cadres_dir())

    for directory in bundled_first_dirs:
        if not os.path.isdir(directory):
            continue
        for fname in sorted(os.listdir(directory)):
            if not fname.lower().endswith(".png"):
                continue
            key = fname.lower()
            if key in BUILTIN_FRAME_FILENAMES and key not in found_by_key:
                full_path = os.path.join(directory, fname)
                found_by_key[key] = (_pretty_frame_name(fname), full_path)

    for directory in _candidate_cadres_dirs():
        if not os.path.isdir(directory):
            continue
        for fname in sorted(os.listdir(directory)):
            if not fname.lower().endswith(".png"):
                continue
            key = fname.lower()
            if key in BUILTIN_FRAME_FILENAMES:
                continue
            if key not in found_by_key:
                full_path = os.path.join(directory, fname)
                found_by_key[key] = (_pretty_frame_name(fname), full_path)

    return sorted(found_by_key.values(), key=lambda item: item[0].lower())


def import_frame_file(source_png: str) -> str:
    """Validate a PNG overlay file and copy it into the user's cadres directory."""
    with Image.open(source_png) as img:
        img.verify()

    target_dir = user_cadres_dir()
    os.makedirs(target_dir, exist_ok=True)
    base_name = os.path.basename(source_png)
    stem, ext = os.path.splitext(base_name)
    if ext.lower() != ".png":
        base_name = f"{stem}.png"

    dest = os.path.join(target_dir, base_name)
    counter = 1
    while os.path.exists(dest) and os.path.abspath(dest) != os.path.abspath(source_png):
        dest = os.path.join(target_dir, f"{stem}_{counter}.png")
        counter += 1

    if os.path.abspath(dest) != os.path.abspath(source_png):
        shutil.copy2(source_png, dest)
    return dest


def get_frame_size(frame_path: str) -> tuple[int, int]:
    """Read native (width, height) of a frame PNG."""
    with Image.open(frame_path) as img:
        return img.size


def _load_photo_via_qt(path: str) -> Image.Image:
    """Fallback decoder using Qt's QImageReader (handles WebP/EXIF in frozen builds)."""
    from PyQt6.QtGui import QImage, QImageReader

    reader = QImageReader(path)
    reader.setAutoTransform(True)
    qimg = reader.read()
    if qimg.isNull():
        err = reader.errorString() or "Format d'image non reconnu"
        raise ValueError(f"{err}: {path}")
    rgba_qimg = qimg.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = rgba_qimg.width(), rgba_qimg.height()
    bpl = rgba_qimg.bytesPerLine()
    ptr = rgba_qimg.constBits()
    raw = bytes(ptr.asarray(rgba_qimg.sizeInBytes()))
    return Image.frombytes("RGBA", (w, h), raw, "raw", "RGBA", bpl)


def load_guest_photo(path: str) -> Image.Image:
    """Load a guest photo (JPG/PNG/WEBP/BMP/GIF/TIFF) with EXIF orientation applied as RGBA."""
    try:
        Image.init()
        with Image.open(path) as raw:
            transposed = ImageOps.exif_transpose(raw)
            return transposed.convert("RGBA")
    except Exception as pil_err:
        try:
            return _load_photo_via_qt(path)
        except Exception as qt_err:
            raise ValueError(f"{pil_err} (repli Qt: {qt_err})") from pil_err


def compute_photo_rect(
    frame_w: int,
    frame_h: int,
    photo_w: int,
    photo_h: int,
    zoom: float = 1.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
) -> tuple[float, float, float, float]:
    """Compute (x, y, width, height) of the guest photo in frame coordinates."""
    safe_pw = max(1, photo_w)
    safe_ph = max(1, photo_h)
    safe_zoom = max(0.20, min(3.00, float(zoom)))
    base_scale = max(frame_w / safe_pw, frame_h / safe_ph)
    scaled_w = safe_pw * base_scale * safe_zoom
    scaled_h = safe_ph * base_scale * safe_zoom
    x = (frame_w - scaled_w) / 2.0 + float(offset_x)
    y = (frame_h - scaled_h) / 2.0 + float(offset_y)
    return (x, y, scaled_w, scaled_h)


def render_photo_frame(cfg: PhotoFrameConfig, opaque_bg: bool = False) -> Image.Image:
    """Composite guest photo behind the selected transparent PNG frame at native resolution."""
    with Image.open(cfg.frame_path) as frame_raw:
        frame_img = frame_raw.convert("RGBA")

    fw, fh = frame_img.size
    bg_rgba = (*tuple(int(BG_DARK.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)), 255) if opaque_bg else (0, 0, 0, 0)
    canvas = Image.new("RGBA", (fw, fh), bg_rgba)

    if cfg.photo_path and os.path.isfile(cfg.photo_path):
        photo_img = load_guest_photo(cfg.photo_path)
        px, py, pw, ph = compute_photo_rect(
            fw,
            fh,
            photo_img.width,
            photo_img.height,
            zoom=cfg.zoom,
            offset_x=cfg.offset_x,
            offset_y=cfg.offset_y,
        )
        resized = photo_img.resize(
            (max(1, int(round(pw))), max(1, int(round(ph)))),
            Image.Resampling.LANCZOS,
        )
        photo_layer = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        photo_layer.paste(resized, (int(round(px)), int(round(py))))
        canvas = Image.alpha_composite(canvas, photo_layer)

    canvas = Image.alpha_composite(canvas, frame_img)
    return canvas


def export_photo_frame(cfg: PhotoFrameConfig, output_path: str) -> tuple[int, int]:
    """Render and export the framed guest photo to JPG or PNG at full frame resolution."""
    ext = os.path.splitext(output_path)[1].lower()
    is_jpeg = ext in (".jpg", ".jpeg")
    composed = render_photo_frame(cfg, opaque_bg=is_jpeg)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    if is_jpeg:
        rgb = Image.new("RGB", composed.size, (18, 18, 18))
        rgb.paste(composed, mask=composed.getchannel("A"))
        rgb.save(output_path, format="JPEG", quality=95, subsampling=0)
    else:
        composed.save(output_path, format="PNG", optimize=True)
    return composed.size


def build_photo_export_filename(frame_name: str, photo_path: str | None, ext: str = ".jpg") -> str:
    """Create a clean timestamped filename for an exported framed guest photo."""
    frame_slug = re.sub(r"[^A-Za-z0-9]+", "_", (frame_name or "CADRE").strip()).strip("_")[:18] or "CADRE"
    photo_stem = os.path.splitext(os.path.basename(photo_path))[0] if photo_path else "Invite"
    photo_slug = re.sub(r"[^A-Za-z0-9]+", "_", photo_stem).strip("_")[:18] or "Invite"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    clean_ext = ext if ext.startswith(".") else f".{ext}"
    return f"GMT_{frame_slug}_{photo_slug}_{stamp}{clean_ext}"
