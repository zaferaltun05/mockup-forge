from __future__ import annotations

import io
import math
from typing import Callable

import numpy as np
from PIL import Image

from .models import ArtLayer, ExportPreset, Point2D, QuadPoints, RenderOptions, TemplateSpec
from .templates import TemplateAssets, get_template_assets


_ROWS = 256  # Rows handled at once, so memory use does not grow with the output size


def parse_hex_color(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6 or any(c not in "0123456789abcdefABCDEF" for c in cleaned):
        raise ValueError(f"Invalid hex color '{hex_color}'. Expected #RRGGBB.")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def validate_quad(quad: QuadPoints) -> None:
    """Accept only a convex quad given clockwise from the top left; anything else cannot be a flat surface."""
    if not all(math.isfinite(v) and -1.0 <= v <= 2.0 for p in quad for v in p):
        raise ValueError("Corner coordinates are out of range.")
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = quad[i], quad[(i + 1) % 4], quad[(i + 2) % 4]
        if (bx - ax) * (cy - by) - (by - ay) * (cx - bx) < 1e-4:
            raise ValueError("The four corners must form a convex shape: top left, top right, bottom right, bottom left.")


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
    # Crop first: Pillow versions differ in whether a negative destination is allowed.
    left, top = max(0, -pos_x), max(0, -pos_y)
    right, bottom = min(new_w, target_w - pos_x), min(new_h, target_h - pos_y)
    if right > left and bottom > top:
        canvas.alpha_composite(resized.crop((left, top, right, bottom)), dest=(pos_x + left, pos_y + top))
    return canvas


def _remap(
    img: Image.Image,
    coords: Callable[[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]],
    margin: float | None = None,
) -> Image.Image:
    """
    Bilinear remap of an RGBA image; coords(xx, yy) returns the source position of each pixel.
    Works on premultiplied color, so transparent neighbors do not darken the edges of the artwork.
    `margin` is the longest move in pixels, if known: only that surrounding of the artwork is computed.
    """
    w, h = img.size
    left, top, right, bottom = 0, 0, w, h
    if margin is not None:
        box = img.getchannel("A").getbbox()
        if box is None:
            return img
        reach = math.ceil(margin) + 1
        left, top = max(0, box[0] - reach), max(0, box[1] - reach)
        right, bottom = min(w, box[2] + reach), min(h, box[3] + reach)
    src = np.pad(np.asarray(img.convert("RGBa")), ((1, 1), (1, 1), (0, 0)))  # Transparent border
    out = np.zeros((h, w, 4), dtype=np.uint8)
    for start in range(top, bottom, _ROWS):
        stop = min(bottom, start + _ROWS)
        yy, xx = np.mgrid[start:stop, left:right].astype(np.float32)
        map_x, map_y = coords(xx, yy)
        map_x = np.clip(map_x + 1.0, 0.0, w + 0.99).astype(np.float32)
        map_y = np.clip(map_y + 1.0, 0.0, h + 0.99).astype(np.float32)
        floor_x, floor_y = np.floor(map_x), np.floor(map_y)
        x0, y0 = floor_x.astype(np.intp), floor_y.astype(np.intp)
        fx, fy = (map_x - floor_x)[..., None], (map_y - floor_y)[..., None]
        upper = src[y0, x0] * (1.0 - fx) + src[y0, x0 + 1] * fx
        lower = src[y0 + 1, x0] * (1.0 - fx) + src[y0 + 1, x0 + 1] * fx
        out[start:stop, left:right] = np.rint(upper * (1.0 - fy) + lower * fy)
    return Image.frombytes("RGBa", (w, h), out.tobytes()).convert("RGBA")


def apply_cylindrical_warp(img: Image.Image, curvature: float) -> Image.Image:
    """Apply horizontal cylindrical curvature warp (ideal for mugs/bottles)."""
    if abs(curvature) < 1e-3:
        return img
    w, h = img.size
    k = min(0.85, abs(curvature))
    half_angle = k * math.pi * 0.5

    def coords(xx: np.ndarray, yy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        nx = (xx / max(1, w - 1)) * 2.0 - 1.0  # -1..1
        theta = np.arcsin(np.clip(nx * math.sin(half_angle), -1.0, 1.0)) / half_angle
        # Subtle vertical bow from viewing the cylinder slightly from above
        bow = (1.0 - nx * nx) * k * 0.085 * h
        return (theta + 1.0) * 0.5 * (w - 1), yy - bow

    return _remap(img, coords)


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

    def coords(xx: np.ndarray, yy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        top, left = int(yy[0, 0]), int(xx[0, 0])
        part = displacement[top : top + xx.shape[0], left : left + xx.shape[1]].astype(np.float32)
        delta = (part - 0.5) * 2.0 * float(strength_px)
        return xx + delta, yy + delta * 0.55

    return _remap(warped_rgba, coords, margin=abs(strength_px))


def recolor_product(
    base_rgb: Image.Image, product_mask: Image.Image, target_hex: str, reference: float = 238.0
) -> Image.Image:
    """
    Luminance-preserving product recoloring: tints only pixels inside product_mask
    while preserving original shadows, highlights, and fabric folds.
    `reference` is the brightness of the unshaded product. Background pixels (mask == 0) stay identical.
    """
    target = np.array(parse_hex_color(target_hex), dtype=np.float32)
    out = np.array(base_rgb.convert("RGB"))
    mask_arr = np.asarray(product_mask.convert("L"))
    for start in range(0, out.shape[0], _ROWS):
        base = out[start : start + _ROWS].astype(np.float32)
        mask = (mask_arr[start : start + _ROWS].astype(np.float32) / 255.0)[..., None]
        lum = (0.299 * base[..., 0] + 0.587 * base[..., 1] + 0.114 * base[..., 2]) / max(1.0, reference)
        recolored = np.clip(target * np.clip(lum, 0.0, 1.15)[..., None], 0.0, 255.0)
        out[start : start + _ROWS] = np.round(base * (1.0 - mask) + recolored * mask)
    return Image.fromarray(out)


def composite_mockup(
    template_id: str | TemplateAssets,
    design: Image.Image | list[ArtLayer] | None,
    options: RenderOptions | None = None,
) -> Image.Image:
    """
    Execute the full non-destructive mockup compositing pipeline.
    `design` is one image placed by the options, a list of artwork layers, or None for the blank product.
    """
    opts = options or RenderOptions()
    assets = (
        template_id
        if isinstance(template_id, TemplateAssets)
        else get_template_assets(template_id, size=opts.canvas_size)
    )
    size = assets.base_rgb.size
    out_w, out_h = size

    # 1. Product color recoloring (if requested and supported)
    base = assets.base_rgb
    if opts.product_color and assets.spec.supports_recolor:
        base = recolor_product(base, assets.product_mask, opts.product_color, assets.recolor_reference)

    if isinstance(design, Image.Image):
        design = [
            ArtLayer(
                image=design,
                fit=opts.fit,
                align_x=opts.align_x,
                align_y=opts.align_y,
                scale=opts.scale,
                rotation_deg=opts.rotation_deg,
                offset_x=opts.offset_x,
                offset_y=opts.offset_y,
            )
        ]
    layers = [layer for layer in design or [] if layer.visible and layer.opacity > 0]
    if not layers:
        return base.copy()

    # 2. Flatten the artwork layers in the local frame of the placement surface
    quad: QuadPoints = opts.quad or assets.spec.default_quad
    validate_quad(quad)
    quad_px: list[Point2D] = [(p[0] * out_w, p[1] * out_h) for p in quad]
    edges = [math.dist(quad_px[i], quad_px[(i + 1) % 4]) for i in range(4)]
    local_w = max(64, int(round(max(edges[0], edges[2]))))
    local_h = max(64, int(round(max(edges[1], edges[3]))))
    surface = Image.new("RGBA", (local_w, local_h), (0, 0, 0, 0))
    for layer in layers:
        placed = prepare_design_canvas(
            layer.image,
            target_w=local_w,
            target_h=local_h,
            fit=layer.fit,
            align_x=layer.align_x,
            align_y=layer.align_y,
            scale=layer.scale,
            rotation_deg=layer.rotation_deg,
            offset_x=layer.offset_x,
            offset_y=layer.offset_y,
        )
        if layer.opacity < 1.0:
            placed.putalpha(placed.getchannel("A").point(lambda a, o=layer.opacity: round(a * o)))
        surface.alpha_composite(placed)

    # 3. Optional cylindrical curvature warp
    curvature = assets.spec.default_curvature if opts.curvature is None else opts.curvature
    surface = apply_cylindrical_warp(surface, curvature)

    # 4. 4-corner perspective homography warp into full canvas
    warped = apply_perspective_warp(surface, size, quad_px)

    # 5. Displacement map remap (fabric folds / pillow puff)
    if assets.spec.has_folds:
        warped = apply_displacement_map(warped, assets.displacement, opts.displacement_strength * (max(size) / 1200.0))

    # 6. Composite onto the base: placement mask, Multiply shadow, Screen highlight.
    # All on premultiplied color: screen(color * shadow, hi) = color * shadow * (1 - hi) + hi.
    out = np.array(base.convert("RGB"))
    box = warped.getchannel("A").getbbox()
    if box is None:
        return Image.fromarray(out)
    left, top, right, bottom = box
    art = np.asarray(warped.convert("RGBa"))
    place_mask = np.asarray(assets.placement_mask.convert("L"))
    opacity = max(0.0, min(1.0, opts.design_opacity))
    shadow_strength = max(0.0, min(1.0, opts.shadow_opacity))
    hi_strength = max(0.0, min(1.0, opts.highlight_opacity))
    for start in range(top, bottom, _ROWS):
        area = (slice(start, min(bottom, start + _ROWS)), slice(left, right))
        cover = (place_mask[area].astype(np.float32) * (opacity / 255.0))[..., None]
        alpha = art[area][..., 3:].astype(np.float32) / 255.0
        shadow = 1.0 - shadow_strength * (1.0 - assets.shadow_map[area].astype(np.float32))[..., None]
        hi = np.clip(assets.highlight_map[area].astype(np.float32) * hi_strength, 0.0, 1.0)[..., None]
        shaded = art[area][..., :3].astype(np.float32) * shadow * (1.0 - hi) + 255.0 * hi * alpha
        out[area] = np.clip(np.rint(out[area] * (1.0 - alpha * cover) + shaded * cover), 0, 255)
    return Image.fromarray(out)


def resolve_framing(framing: str, spec: TemplateSpec) -> str:
    """Drawn templates have a plain backdrop that can be extended; photos are cropped unless asked otherwise."""
    if framing == "auto":
        return "crop" if spec.kind == "user" else "extend"
    if framing not in ("crop", "extend"):
        raise ValueError(f"Unknown framing '{framing}'.")
    return framing


def render_size_for(preset: ExportPreset, spec: TemplateSpec, framing: str) -> int:
    """Long edge to render at so that the export is not an enlarged small picture."""
    scales = (preset.width / spec.aspect, float(preset.height))  # Render height needed per direction
    height = max(scales) if framing == "crop" else min(scales)
    return max(200, min(spec.max_size, math.ceil(max(height, height * spec.aspect))))


def export_image_bytes(img: Image.Image, preset: ExportPreset, framing: str = "crop") -> bytes:
    """Bring to the exact preset size and encode as PNG/JPEG/WebP with DPI metadata."""
    target = (preset.width, preset.height)
    out_img = img
    if img.size != target:
        ratios = (target[0] / img.width, target[1] / img.height)
        scale = max(ratios) if framing == "crop" else min(ratios)
        limit = max if framing == "crop" else min
        new_size = tuple(limit(t, max(1, round(v * scale))) for t, v in zip(target, img.size))
        out_img = img if new_size == img.size else img.resize(new_size, Image.Resampling.LANCZOS)
        left, top = abs(new_size[0] - target[0]) // 2, abs(new_size[1] - target[1]) // 2
        if framing == "crop":
            out_img = out_img.crop((left, top, left + target[0], top + target[1]))
        elif new_size != target:
            rest = (target[0] - new_size[0] - left, target[1] - new_size[1] - top)
            out_img = Image.fromarray(np.pad(np.asarray(out_img), ((top, rest[1]), (left, rest[0]), (0, 0)), mode="edge"))

    buf = io.BytesIO()
    fmt = preset.format.upper()
    dpi = (preset.dpi, preset.dpi)
    if fmt == "PNG":
        out_img.save(buf, format="PNG", dpi=dpi)
    elif fmt == "JPEG":
        out_img.convert("RGB").save(buf, format="JPEG", quality=preset.quality, dpi=dpi, subsampling=0)
    elif fmt == "WEBP":
        exif = Image.Exif()  # WebP has no DPI field of its own; EXIF carries it
        exif[0x011A], exif[0x011B], exif[0x0128] = float(preset.dpi), float(preset.dpi), 2
        out_img.save(buf, format="WEBP", quality=preset.quality, method=4, exif=exif)
    else:
        raise ValueError(f"Unsupported export format '{fmt}'.")
    return buf.getvalue()
