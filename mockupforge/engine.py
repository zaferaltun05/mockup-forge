from __future__ import annotations

import io
import math
import numpy as np
from PIL import Image

from .models import ExportPreset, Point2D, QuadPoints, RenderOptions
from .templates import TemplateAssets, get_template_assets


def parse_hex_color(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color '{hex_color}'. Expected #RRGGBB.")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def solve_perspective_coeffs(
    dst_pts: list[Point2D], src_pts: list[Point2D]
) -> tuple[float, float, float, float, float, float, float, float]:
    """
    Solve 8-parameter perspective homography mapping destination (x, y) -> source (u, v)
    for PIL.Image.Transform.PERSPECTIVE.
    """
    matrix = []
    rhs = []
    for (x, y), (u, v) in zip(dst_pts, src_pts):
        matrix.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        rhs.append(u)
        matrix.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        rhs.append(v)

    A = np.array(matrix, dtype=np.float64)
    b = np.array(rhs, dtype=np.float64)
    coeffs = np.linalg.solve(A, b)
    return tuple(float(c) for c in coeffs)  # type: ignore[return-value]


def prepare_design_canvas(
    design: Image.Image,
    target_w: int,
    target_h: int,
    fit: str = "contain",
    align_x: str = "center",
    align_y: str = "center",
    scale: float = 0.88,
    rotation_deg: float = 0.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
) -> Image.Image:
    """Place a transparent RGBA design inside the local placement surface with alignment, scale, and rotation."""
    rgba = design.convert("RGBA")
    if abs(rotation_deg) > 1e-3:
        rgba = rgba.rotate(-rotation_deg, resample=Image.Resampling.BICUBIC, expand=True)

    src_w, src_h = rgba.size
    if src_w == 0 or src_h == 0:
        return Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))

    clamped_scale = max(0.1, min(2.5, float(scale)))
    if fit == "stretch":
        new_w = max(1, int(round(target_w * clamped_scale)))
        new_h = max(1, int(round(target_h * clamped_scale)))
    else:
        ratio_w = target_w / src_w
        ratio_h = target_h / src_h
        base_ratio = max(ratio_w, ratio_h) if fit == "cover" else min(ratio_w, ratio_h)
        new_w = max(1, int(round(src_w * base_ratio * clamped_scale)))
        new_h = max(1, int(round(src_h * base_ratio * clamped_scale)))

    resized = rgba.resize((new_w, new_h), Image.Resampling.LANCZOS)

    if align_x == "left":
        pos_x = 0
    elif align_x == "right":
        pos_x = target_w - new_w
    else:
        pos_x = (target_w - new_w) // 2

    if align_y == "top":
        pos_y = 0
    elif align_y == "bottom":
        pos_y = target_h - new_h
    else:
        pos_y = (target_h - new_h) // 2

    pos_x += int(round(offset_x * target_w))
    pos_y += int(round(offset_y * target_h))

    canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    canvas.alpha_composite(resized, dest=(pos_x, pos_y))
    return canvas


def _bilinear_sample_rgba(img_arr: np.ndarray, map_x: np.ndarray, map_y: np.ndarray) -> np.ndarray:
    """Bilinearly sample an RGBA float32 array at arbitrary (map_x, map_y) coordinates; out-of-bounds -> transparent."""
    h, w, _ = img_arr.shape
    valid = (map_x >= 0.0) & (map_x <= w - 1.001) & (map_y >= 0.0) & (map_y <= h - 1.001)

    x0 = np.clip(np.floor(map_x).astype(np.int32), 0, w - 2)
    y0 = np.clip(np.floor(map_y).astype(np.int32), 0, h - 2)
    x1 = x0 + 1
    y1 = y0 + 1

    fx = np.clip(map_x - x0, 0.0, 1.0)[..., None]
    fy = np.clip(map_y - y0, 0.0, 1.0)[..., None]

    c00 = img_arr[y0, x0]
    c10 = img_arr[y0, x1]
    c01 = img_arr[y1, x0]
    c11 = img_arr[y1, x1]

    top = c00 * (1.0 - fx) + c10 * fx
    bot = c01 * (1.0 - fx) + c11 * fx
    sampled = top * (1.0 - fy) + bot * fy
    sampled[~valid] = 0.0
    return sampled


def apply_cylindrical_warp(img: Image.Image, curvature: float) -> Image.Image:
    """Apply horizontal cylindrical curvature warp (ideal for mugs/bottles)."""
    if abs(curvature) < 1e-3:
        return img
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    h, w, _ = arr.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / max(1, w - 1)) * 2.0 - 1.0  # -1..1
    ny = (yy / max(1, h - 1)) * 2.0 - 1.0  # -1..1

    # Horizontal cylindrical foreshortening via arcsin projection
    k = min(0.85, max(0.0, abs(curvature)))
    theta = np.arcsin(np.clip(nx * math.sin(k * math.pi * 0.5 + 0.001), -0.999, 0.999)) / (k * math.pi * 0.5 + 0.001)
    src_x = (theta + 1.0) * 0.5 * (w - 1)
    # Subtle vertical bow from viewing cylinder slightly from above
    bow = (1.0 - nx * nx) * k * 0.085 * h
    src_y = yy - bow

    warped = _bilinear_sample_rgba(arr, src_x, src_y)
    return Image.fromarray(np.clip(warped, 0, 255).astype(np.uint8), mode="RGBA")


def apply_perspective_warp(design_rgba: Image.Image, out_size: tuple[int, int], quad_px: list[Point2D]) -> Image.Image:
    """Warp a rectangular RGBA image into an arbitrary 4-corner destination quad (TL, TR, BR, BL)."""
    w, h = design_rgba.size
    src_pts: list[Point2D] = [(0.0, 0.0), (float(w), 0.0), (float(w), float(h)), (0.0, float(h))]
    coeffs = solve_perspective_coeffs(quad_px, src_pts)
    return design_rgba.transform(out_size, Image.Transform.PERSPECTIVE, coeffs, resample=Image.Resampling.BICUBIC)


def apply_displacement_map(
    warped_rgba: Image.Image, displacement: np.ndarray, strength_px: float
) -> Image.Image:
    """Remap RGBA pixels along a grayscale displacement map (0.5 = neutral)."""
    if abs(strength_px) < 1e-3:
        return warped_rgba
    arr = np.asarray(warped_rgba.convert("RGBA"), dtype=np.float32)
    h, w, _ = arr.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    delta = (displacement - 0.5) * 2.0 * float(strength_px)
    map_x = xx + delta
    map_y = yy + delta * 0.55
    remapped = _bilinear_sample_rgba(arr, map_x, map_y)
    return Image.fromarray(np.clip(remapped, 0, 255).astype(np.uint8), mode="RGBA")


def recolor_product(base_rgb: Image.Image, product_mask: Image.Image, target_hex: str) -> Image.Image:
    """
    Luminance-preserving product recoloring: tints only pixels inside product_mask
    while preserving original shadows, highlights, and fabric folds.
    Background pixels (mask == 0) remain byte-for-byte identical.
    """
    tr, tg, tb = parse_hex_color(target_hex)
    base = np.asarray(base_rgb.convert("RGB"), dtype=np.float32)
    mask = (np.asarray(product_mask.convert("L"), dtype=np.float32) / 255.0)[..., None]

    # Relative luminance normalized to neutral white product (~238)
    lum = (0.299 * base[..., 0] + 0.587 * base[..., 1] + 0.114 * base[..., 2]) / 238.0
    lum = np.clip(lum, 0.0, 1.15)[..., None]

    target = np.array([tr, tg, tb], dtype=np.float32)
    recolored = np.clip(target * lum, 0.0, 255.0)

    out = base * (1.0 - mask) + recolored * mask
    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGB")


def composite_mockup(
    template_id: str | TemplateAssets,
    design_img: Image.Image | None,
    options: RenderOptions | None = None,
) -> Image.Image:
    """Execute the full non-destructive mockup compositing pipeline."""
    opts = options or RenderOptions()
    assets = (
        template_id
        if isinstance(template_id, TemplateAssets)
        else get_template_assets(template_id, size=opts.canvas_size)
    )
    s = assets.base_rgb.size[0]

    # 1. Product color recoloring (if requested and supported)
    base = assets.base_rgb
    if opts.product_color and assets.spec.supports_recolor:
        base = recolor_product(base, assets.product_mask, opts.product_color)

    if design_img is None:
        return base.copy()

    # 2. Prepare design in local placement coordinate frame
    quad: QuadPoints = opts.quad or assets.spec.default_quad
    quad_px: list[Point2D] = [(p[0] * s, p[1] * s) for p in quad]

    # Estimate local surface resolution from quad edge lengths
    top_w = math.hypot(quad_px[1][0] - quad_px[0][0], quad_px[1][1] - quad_px[0][1])
    bot_w = math.hypot(quad_px[2][0] - quad_px[3][0], quad_px[2][1] - quad_px[3][1])
    left_h = math.hypot(quad_px[3][0] - quad_px[0][0], quad_px[3][1] - quad_px[0][1])
    right_h = math.hypot(quad_px[2][0] - quad_px[1][0], quad_px[2][1] - quad_px[1][1])
    local_w = max(64, int(round(max(top_w, bot_w))))
    local_h = max(64, int(round(max(left_h, right_h))))

    prepared = prepare_design_canvas(
        design_img,
        target_w=local_w,
        target_h=local_h,
        fit=opts.fit,
        align_x=opts.align_x,
        align_y=opts.align_y,
        scale=opts.scale,
        rotation_deg=opts.rotation_deg,
        offset_x=opts.offset_x,
        offset_y=opts.offset_y,
    )

    # 3. Optional cylindrical curvature warp
    curvature = assets.spec.default_curvature if opts.curvature is None else opts.curvature
    if abs(curvature) > 1e-3:
        prepared = apply_cylindrical_warp(prepared, curvature)

    # 4. 4-corner perspective homography warp into full canvas
    warped = apply_perspective_warp(prepared, (s, s), quad_px)

    # 5. Displacement map remap (fabric folds / pillow puff)
    scaled_disp = opts.displacement_strength * (s / 1200.0)
    if abs(scaled_disp) > 1e-3:
        warped = apply_displacement_map(warped, assets.displacement, scaled_disp)

    # 6. Composite onto recolored base with placement mask + Multiply shadow + Screen highlight
    base_arr = np.asarray(base.convert("RGB"), dtype=np.float32) / 255.0
    warp_arr = np.asarray(warped.convert("RGBA"), dtype=np.float32) / 255.0
    place_mask = np.asarray(assets.placement_mask.convert("L"), dtype=np.float32) / 255.0

    alpha = np.clip(warp_arr[..., 3] * place_mask * max(0.0, min(1.0, opts.design_opacity)), 0.0, 1.0)[..., None]
    design_rgb = warp_arr[..., :3]

    # Fabric fold shadow (Multiply modulation)
    shadow_strength = max(0.0, min(1.0, opts.shadow_opacity))
    shadow_factor = (1.0 - shadow_strength) + shadow_strength * assets.shadow_map[..., None]
    shaded_design = design_rgb * shadow_factor

    # Specular / rim highlight (Screen blend)
    hi_strength = max(0.0, min(1.0, opts.highlight_opacity))
    hi = np.clip(assets.highlight_map[..., None] * hi_strength, 0.0, 1.0)
    shaded_design = 1.0 - (1.0 - shaded_design) * (1.0 - hi)

    final_rgb = base_arr * (1.0 - alpha) + shaded_design * alpha
    return Image.fromarray(np.clip(np.round(final_rgb * 255.0), 0, 255).astype(np.uint8), mode="RGB")


def export_image_bytes(
    img: Image.Image,
    preset: ExportPreset,
) -> bytes:
    """Resize to preset dimensions (aspect-safe pad/crop) and encode PNG/JPEG/WEBP with DPI metadata."""
    target_w, target_h = preset.width, preset.height
    src_w, src_h = img.size

    if (src_w, src_h) != (target_w, target_h):
        # Aspect-preserving cover crop so studio mockup fills Etsy/Shopify listing cleanly
        scale = max(target_w / src_w, target_h / src_h)
        new_w = max(target_w, int(round(src_w * scale)))
        new_h = max(target_h, int(round(src_h * scale)))
        resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        left = (new_w - target_w) // 2
        top = (new_h - target_h) // 2
        out_img = resized.crop((left, top, left + target_w, top + target_h))
    else:
        out_img = img

    buf = io.BytesIO()
    fmt = preset.format.upper()
    if fmt == "PNG":
        out_img.save(buf, format="PNG", dpi=(preset.dpi, preset.dpi), optimize=True)
    elif fmt == "JPEG":
        out_img.convert("RGB").save(buf, format="JPEG", quality=preset.quality, dpi=(preset.dpi, preset.dpi), subsampling=0)
    elif fmt == "WEBP":
        out_img.save(buf, format="WEBP", quality=preset.quality, method=4)
    else:
        raise ValueError(f"Unsupported export format '{fmt}'.")
    return buf.getvalue()
