"""Local, offline portrait & reportage photo retouching engine for GMT Studio."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from datetime import datetime

import cv2
import numpy as np
from PIL import Image

from core.photo_frame_renderer import load_guest_photo


@dataclass
class RetouchSettings:
    """Non-destructive retouching parameters for GMT Studio Module 3."""

    auto_white_balance: float = 0.0   # 0 .. 100
    exposure: float = 0.0             # -100 .. 100
    shadows: float = 0.0              # -100 .. 100
    highlights: float = 0.0           # -100 .. 100
    temperature: float = 0.0          # -100 .. 100
    contrast: float = 0.0             # -100 .. 100
    vibrance: float = 0.0             # -100 .. 100
    skin_smooth: float = 0.0          # 0 .. 100
    denoise: float = 0.0              # 0 .. 100
    sharpness: float = 0.0            # 0 .. 100

    def is_neutral(self) -> bool:
        """Return True if all parameters are effectively zero."""
        return (
            abs(self.auto_white_balance) < 1e-4
            and abs(self.exposure) < 1e-4
            and abs(self.shadows) < 1e-4
            and abs(self.highlights) < 1e-4
            and abs(self.temperature) < 1e-4
            and abs(self.contrast) < 1e-4
            and abs(self.vibrance) < 1e-4
            and abs(self.skin_smooth) < 1e-4
            and abs(self.denoise) < 1e-4
            and abs(self.sharpness) < 1e-4
        )


RETOUCH_PRESETS: dict[str, tuple[str, RetouchSettings]] = {
    "auto_studio_gmt": (
        "Auto Studio GMT",
        RetouchSettings(
            auto_white_balance=58.0,
            exposure=14.0,
            shadows=34.0,
            highlights=-26.0,
            temperature=12.0,
            contrast=18.0,
            vibrance=22.0,
            skin_smooth=22.0,
            denoise=12.0,
            sharpness=36.0,
        ),
    ),
    "reportage_exterieur": (
        "Reportage Extérieur",
        RetouchSettings(
            auto_white_balance=45.0,
            exposure=4.0,
            shadows=42.0,
            highlights=-52.0,
            temperature=8.0,
            contrast=16.0,
            vibrance=26.0,
            skin_smooth=10.0,
            denoise=10.0,
            sharpness=32.0,
        ),
    ),
    "portrait_doux": (
        "Portrait Doux",
        RetouchSettings(
            auto_white_balance=50.0,
            exposure=18.0,
            shadows=38.0,
            highlights=-22.0,
            temperature=16.0,
            contrast=10.0,
            vibrance=14.0,
            skin_smooth=40.0,
            denoise=20.0,
            sharpness=24.0,
        ),
    ),
    "reset": (
        "Réinitialiser",
        RetouchSettings(),
    ),
}


def get_preset_settings(preset_id: str) -> RetouchSettings:
    """Return a fresh copy of the requested preset's RetouchSettings."""
    _, preset = RETOUCH_PRESETS[preset_id]
    return replace(preset)


def load_retouch_source(path: str) -> Image.Image:
    """Load an image file (JPG/PNG/WEBP/BMP/TIFF) with EXIF orientation applied."""
    return load_guest_photo(path)


def make_preview_image(image: Image.Image, max_side: int = 1400) -> Image.Image:
    """Return an appropriately sized copy for responsive live Before/After preview."""
    if max(image.width, image.height) <= max_side:
        return image.copy()
    preview = image.copy()
    preview.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return preview


def _apply_soft_gray_world(rgb_f: np.ndarray, strength: float) -> np.ndarray:
    """Apply soft Gray-World white balance normalization without shifting clipped regions."""
    amount = float(np.clip(strength, 0.0, 100.0)) / 100.0
    if amount <= 0.0:
        return rgb_f

    lum = 0.2126 * rgb_f[:, :, 0] + 0.7152 * rgb_f[:, :, 1] + 0.0722 * rgb_f[:, :, 2]
    valid = (lum > 18.0 / 255.0) & (lum < 245.0 / 255.0)
    if np.count_nonzero(valid) < 64:
        means = np.mean(rgb_f.reshape(-1, 3), axis=0)
    else:
        means = np.mean(rgb_f[valid], axis=0)

    means = np.maximum(means, 1e-4)
    gray = float(np.mean(means))
    gains = np.clip(gray / means, 0.82, 1.22).astype(np.float32)
    blended_gains = (1.0 - amount) + amount * gains
    return np.clip(rgb_f * blended_gains[None, None, :], 0.0, 1.0)


def _apply_exposure_with_highlight_protection(rgb_f: np.ndarray, exposure: float) -> np.ndarray:
    """Adjust exposure EV smoothly with soft shoulder roll-off above 0.80 to protect whites."""
    val = float(np.clip(exposure, -100.0, 100.0))
    if abs(val) < 1e-4:
        return rgb_f

    ev = (val / 100.0) * 0.90
    gain = float(2.0 ** ev)
    if gain > 1.0:
        # Smooth roll-off prevents blown highlights on shirts/white backgrounds
        lum = 0.2126 * rgb_f[:, :, 0] + 0.7152 * rgb_f[:, :, 1] + 0.0722 * rgb_f[:, :, 2]
        protect = np.clip((lum - 0.76) / 0.24, 0.0, 1.0)
        effective_gain = 1.0 + (gain - 1.0) * (1.0 - 0.65 * protect[:, :, None])
        return np.clip(rgb_f * effective_gain, 0.0, 1.0)
    return np.clip(rgb_f * gain, 0.0, 1.0)


def _apply_lab_tonal_and_warmth(
    rgb_u8: np.ndarray,
    shadows: float,
    highlights: float,
    temperature: float,
    contrast: float,
) -> np.ndarray:
    """Refine shadows/face lift, highlight recovery, warmth, and balanced clarity in CIE LAB."""
    has_shadows = abs(shadows) >= 1e-4
    has_highlights = abs(highlights) >= 1e-4
    has_temp = abs(temperature) >= 1e-4
    has_contrast = abs(contrast) >= 1e-4
    if not (has_shadows or has_highlights or has_temp or has_contrast):
        return rgb_u8

    lab = cv2.cvtColor(np.ascontiguousarray(rgb_u8), cv2.COLOR_RGB2LAB)
    l_f = lab[:, :, 0].astype(np.float32) / 255.0
    a_f = lab[:, :, 1].astype(np.float32)
    b_f = lab[:, :, 2].astype(np.float32)

    if has_shadows:
        s_amt = float(np.clip(shadows, -100.0, 100.0)) / 100.0
        shadow_mask = np.clip(1.0 - l_f, 0.0, 1.0) ** 1.65
        if s_amt > 0.0:
            # Gentle local CLAHE mixed with smooth shadow curve lifts faces cleanly
            tile = 8
            clahe = cv2.createCLAHE(clipLimit=1.0 + 1.15 * s_amt, tileGridSize=(tile, tile))
            l_clahe = clahe.apply(lab[:, :, 0]).astype(np.float32) / 255.0
            l_curve = np.power(np.clip(l_f, 1e-5, 1.0), 1.0 - 0.36 * s_amt)
            l_lifted = 0.72 * l_curve + 0.28 * l_clahe
            l_f = l_f + (l_lifted - l_f) * (0.85 * shadow_mask + 0.15) * min(1.0, s_amt * 1.15)
        else:
            l_dark = np.power(np.clip(l_f, 1e-5, 1.0), 1.0 + 0.45 * abs(s_amt))
            l_f = l_f + (l_dark - l_f) * shadow_mask

    if has_highlights:
        h_amt = float(np.clip(highlights, -100.0, 100.0)) / 100.0
        hl_mask = np.clip((l_f - 0.45) / 0.55, 0.0, 1.0) ** 1.35
        l_f = np.clip(l_f + h_amt * 0.24 * hl_mask, 0.0, 1.0)

    if has_contrast:
        c_amt = float(np.clip(contrast, -100.0, 100.0)) / 100.0
        if c_amt >= 0.0:
            # Balanced S-curve around 0.5 + gentle midtone local clarity
            centered = l_f - 0.5
            s_curve = 0.5 + centered * (1.0 + 0.38 * c_amt) - 0.12 * c_amt * (centered ** 3) * 4.0
            l_u8_tmp = np.clip(s_curve * 255.0, 0.0, 255.0).astype(np.uint8)
            radius = max(3.0, min(rgb_u8.shape[0], rgb_u8.shape[1]) * 0.015)
            local_mean = cv2.GaussianBlur(l_u8_tmp.astype(np.float32) / 255.0, (0, 0), sigmaX=radius)
            mid_mask = 1.0 - np.abs(s_curve - 0.5) * 1.4
            mid_mask = np.clip(mid_mask, 0.0, 1.0)
            l_f = np.clip(s_curve + 0.20 * c_amt * mid_mask * (s_curve - local_mean), 0.0, 1.0)
        else:
            l_f = np.clip(0.5 + (l_f - 0.5) * (1.0 + 0.45 * c_amt), 0.0, 1.0)

    if has_temp:
        t_amt = float(np.clip(temperature, -100.0, 100.0)) / 100.0
        # Midtone emphasis prevents tinting pure white walls or pure black hair
        mid_weight = np.clip(1.0 - ((l_f - 0.5) * 1.7) ** 2, 0.25, 1.0)
        b_f = np.clip(b_f + t_amt * 13.0 * mid_weight, 0.0, 255.0)
        a_f = np.clip(a_f + t_amt * 2.2 * mid_weight, 0.0, 255.0)

    lab[:, :, 0] = np.clip(np.round(l_f * 255.0), 0.0, 255.0).astype(np.uint8)
    lab[:, :, 1] = np.clip(np.round(a_f), 0.0, 255.0).astype(np.uint8)
    lab[:, :, 2] = np.clip(np.round(b_f), 0.0, 255.0).astype(np.uint8)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)


def _apply_vibrance(rgb_u8: np.ndarray, vibrance: float) -> np.ndarray:
    """Boost muted colors while gently protecting already-saturated hues and natural skin tones."""
    val = float(np.clip(vibrance, -100.0, 100.0))
    if abs(val) < 1e-4:
        return rgb_u8

    hsv = cv2.cvtColor(np.ascontiguousarray(rgb_u8), cv2.COLOR_RGB2HSV).astype(np.float32)
    h = hsv[:, :, 0]
    s = hsv[:, :, 1] / 255.0
    v = hsv[:, :, 2] / 255.0

    amt = val / 100.0
    if amt > 0.0:
        # Less boost where saturation is already high; softer boost on warm skin hues (H in 0..24)
        skin_guard = np.where((h <= 25.0) | (h >= 170.0), 0.55, 1.0)
        lum_guard = np.clip((v - 0.06) / 0.20, 0.0, 1.0)
        boost = 1.0 + amt * 0.58 * (1.0 - s) * skin_guard * lum_guard
        s_out = np.clip(s * boost, 0.0, 1.0)
    else:
        s_out = np.clip(s * (1.0 + amt * 0.75), 0.0, 1.0)

    hsv[:, :, 1] = np.clip(np.round(s_out * 255.0), 0.0, 255.0)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)


def _apply_skin_smooth_and_shine_control(rgb_u8: np.ndarray, skin_smooth: float) -> np.ndarray:
    """Apply subtle edge-preserving skin smoothing & shine dampening while keeping eyes sharp."""
    amt = float(np.clip(skin_smooth, 0.0, 100.0)) / 100.0
    if amt <= 0.0:
        return rgb_u8

    ycrcb = cv2.cvtColor(np.ascontiguousarray(rgb_u8), cv2.COLOR_RGB2YCrCb)
    y_ch = ycrcb[:, :, 0].astype(np.float32)
    cr = ycrcb[:, :, 1]
    cb = ycrcb[:, :, 2]

    # Broad natural skin range (inclusive across darker and lighter skin complexions)
    skin_bin = ((cr >= 132) & (cr <= 178) & (cb >= 74) & (cb <= 134) & (ycrcb[:, :, 0] >= 35)).astype(np.float32)
    skin_mask = cv2.GaussianBlur(skin_bin, (0, 0), sigmaX=7.0)

    # Protect strong structural edges (eyes, lashes, eyebrows, lips, glasses, fabric textures)
    gx = cv2.Sobel(y_ch, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(y_ch, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.sqrt(gx * gx + gy * gy)
    edge_protect = 1.0 - np.clip((grad - 22.0) / 55.0, 0.0, 1.0)
    mask = np.clip(skin_mask * edge_protect * (0.68 * amt), 0.0, 0.72)[:, :, None]

    # Scale bilateral diameter reasonably with image resolution
    min_dim = min(rgb_u8.shape[0], rgb_u8.shape[1])
    diam = 7 if min_dim <= 1600 else 11
    sigma_color = 18.0 + 26.0 * amt
    sigma_space = 14.0 + 16.0 * amt
    smoothed = cv2.bilateralFilter(np.ascontiguousarray(rgb_u8), diam, sigma_color, sigma_space).astype(np.float32)

    base_f = rgb_u8.astype(np.float32)
    out = base_f * (1.0 - mask) + smoothed * mask

    # Mild shine softening on specular skin hotspots
    lum = (0.2126 * out[:, :, 0] + 0.7152 * out[:, :, 1] + 0.0722 * out[:, :, 2]) / 255.0
    shine_mask = np.clip((lum - 0.74) / 0.24, 0.0, 1.0) * skin_mask * edge_protect
    out = out * (1.0 - 0.14 * amt * shine_mask[:, :, None])
    return np.clip(np.round(out), 0.0, 255.0).astype(np.uint8)


def _apply_denoise(rgb_u8: np.ndarray, denoise: float) -> np.ndarray:
    """Reduce high-frequency chroma/luma grain subtly without washing out facial detail."""
    amt = float(np.clip(denoise, 0.0, 100.0)) / 100.0
    if amt <= 0.0:
        return rgb_u8

    ycrcb = cv2.cvtColor(np.ascontiguousarray(rgb_u8), cv2.COLOR_RGB2YCrCb)
    y_u8 = ycrcb[:, :, 0]
    cr_smooth = cv2.GaussianBlur(ycrcb[:, :, 1], (0, 0), sigmaX=0.8 + 1.2 * amt)
    cb_smooth = cv2.GaussianBlur(ycrcb[:, :, 2], (0, 0), sigmaX=0.8 + 1.2 * amt)

    y_bilat = cv2.bilateralFilter(y_u8, 5, 10.0 + 14.0 * amt, 8.0 + 10.0 * amt)
    y_blend = np.clip(np.round((1.0 - 0.55 * amt) * y_u8.astype(np.float32) + (0.55 * amt) * y_bilat.astype(np.float32)), 0.0, 255.0).astype(np.uint8)

    ycrcb[:, :, 0] = y_blend
    ycrcb[:, :, 1] = np.clip(np.round((1.0 - 0.65 * amt) * ycrcb[:, :, 1].astype(np.float32) + (0.65 * amt) * cr_smooth.astype(np.float32)), 0.0, 255.0).astype(np.uint8)
    ycrcb[:, :, 2] = np.clip(np.round((1.0 - 0.65 * amt) * ycrcb[:, :, 2].astype(np.float32) + (0.65 * amt) * cb_smooth.astype(np.float32)), 0.0, 255.0).astype(np.uint8)
    return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB)


def _apply_luminance_sharpness(rgb_u8: np.ndarray, sharpness: float) -> np.ndarray:
    """Apply crisp luminance-only Unsharp Mask for eyes and details without color fringes."""
    amt = float(np.clip(sharpness, 0.0, 100.0)) / 100.0
    if amt <= 0.0:
        return rgb_u8

    lab = cv2.cvtColor(np.ascontiguousarray(rgb_u8), cv2.COLOR_RGB2LAB)
    l_f = lab[:, :, 0].astype(np.float32)

    min_dim = min(rgb_u8.shape[0], rgb_u8.shape[1])
    sigma = float(np.clip(min_dim / 900.0, 0.85, 2.2))
    blurred = cv2.GaussianBlur(l_f, (0, 0), sigmaX=sigma)
    detail = l_f - blurred

    # Ignore micro-noise below threshold
    threshold = 2.0
    mask = np.abs(detail) > threshold
    gain = 1.25 * amt
    sharpened = np.where(mask, l_f + gain * detail, l_f)
    lab[:, :, 0] = np.clip(np.round(sharpened), 0.0, 255.0).astype(np.uint8)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)


def apply_retouch(image: Image.Image, settings: RetouchSettings) -> Image.Image:
    """Run the non-destructive GMT Studio retouch pipeline on a PIL image."""
    if settings.is_neutral():
        return image.copy()

    has_alpha = image.mode in ("RGBA", "LA") or ("transparency" in image.info)
    alpha_band = None
    if has_alpha:
        rgba = image.convert("RGBA")
        alpha_band = rgba.getchannel("A")
        rgb_pil = rgba.convert("RGB")
    else:
        rgb_pil = image.convert("RGB")

    rgb_f = np.asarray(rgb_pil, dtype=np.float32) / 255.0
    rgb_f = _apply_soft_gray_world(rgb_f, settings.auto_white_balance)
    rgb_f = _apply_exposure_with_highlight_protection(rgb_f, settings.exposure)

    rgb_u8 = np.clip(np.round(rgb_f * 255.0), 0.0, 255.0).astype(np.uint8)
    rgb_u8 = _apply_lab_tonal_and_warmth(
        rgb_u8,
        shadows=settings.shadows,
        highlights=settings.highlights,
        temperature=settings.temperature,
        contrast=settings.contrast,
    )
    rgb_u8 = _apply_vibrance(rgb_u8, settings.vibrance)
    rgb_u8 = _apply_skin_smooth_and_shine_control(rgb_u8, settings.skin_smooth)
    rgb_u8 = _apply_denoise(rgb_u8, settings.denoise)
    rgb_u8 = _apply_luminance_sharpness(rgb_u8, settings.sharpness)

    result = Image.fromarray(rgb_u8)
    if alpha_band is not None:
        extrema = alpha_band.getextrema()
        if extrema != (255, 255):
            result = result.convert("RGBA")
            result.putalpha(alpha_band)
    return result


def build_retouch_export_filename(source_path: str | None, ext: str = ".jpg") -> str:
    """Build a clean timestamped filename for retouched photo export."""
    clean_ext = ext if ext.startswith(".") else f".{ext}"
    clean_ext = clean_ext.lower()
    if clean_ext not in (".jpg", ".jpeg", ".png"):
        clean_ext = ".jpg"

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if source_path:
        stem = os.path.splitext(os.path.basename(source_path))[0].strip()
        if stem:
            return f"{stem}_GMT_Pro_{stamp}{clean_ext}"
    return f"Photo_GMT_Pro_{stamp}{clean_ext}"


def export_retouched_photo(
    source_image: Image.Image,
    settings: RetouchSettings,
    output_path: str,
    jpg_quality: int = 95,
) -> str:
    """Render full-resolution retouched image and save it as PNG or JPG (95%)."""
    parent = os.path.dirname(output_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    final_img = apply_retouch(source_image, settings)
    ext = os.path.splitext(output_path)[1].lower()
    if ext == ".png":
        final_img.save(output_path, format="PNG", optimize=True)
    else:
        if final_img.mode == "RGBA":
            bg = Image.new("RGB", final_img.size, (255, 255, 255))
            bg.paste(final_img, mask=final_img.split()[3])
            rgb_out = bg
        else:
            rgb_out = final_img.convert("RGB")
        rgb_out.save(
            output_path,
            format="JPEG",
            quality=int(np.clip(jpg_quality, 50, 100)),
            subsampling=0,
            optimize=True,
        )
    return output_path
