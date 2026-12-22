from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .models import TemplateSpec


@dataclass
class TemplateAssets:
    spec: TemplateSpec
    base_rgb: Image.Image  # Neutral studio photo + white/light product with realistic shading
    product_mask: Image.Image  # L mode (0..255) mask of recolorable/clippable product body
    placement_mask: Image.Image  # L mode (0..255) mask where artwork is allowed to appear
    displacement: np.ndarray  # (H, W) in [0.0, 1.0], 0.5 = neutral
    shadow_map: np.ndarray  # (H, W) in [0.0, 1.0], 1.0 = no shadow, <1.0 = crease/fold shadow
    highlight_map: np.ndarray  # (H, W) in [0.0, 1.0], 0.0 = no highlight, >0 = specular/rim
    recolor_reference: float = 238.0  # Brightness of the unshaded product; a new color appears unchanged there

    def __post_init__(self) -> None:
        # Half precision is enough for the maps and halves what a large render keeps in memory.
        self.displacement = self.displacement.astype(np.float16)
        self.shadow_map = self.shadow_map.astype(np.float16)
        self.highlight_map = self.highlight_map.astype(np.float16)


TEMPLATES: dict[str, TemplateSpec] = {
    "tshirt": TemplateSpec(
        id="tshirt",
        name_en="Classic Cotton T-Shirt",
        name_tr="Klasik Pamuklu Tişört",
        category="Apparel",
        default_quad=((0.33, 0.27), (0.67, 0.27), (0.67, 0.72), (0.33, 0.72)),
        default_curvature=0.0,
        default_color="#F3F1EC",
        supports_recolor=True,
        description_en="Flat-lay studio cotton tee with soft vertical drape folds.",
        description_tr="Yumuşak dikey kumaş kıvrımlarına sahip stüdyo pamuklu tişört.",
    ),
    "mug": TemplateSpec(
        id="mug",
        name_en="Ceramic Coffee Mug",
        name_tr="Seramik Kahve Kupası",
        category="Home",
        default_quad=((0.26, 0.30), (0.65, 0.30), (0.65, 0.74), (0.26, 0.74)),
        default_curvature=0.34,
        default_color="#F6F5F2",
        supports_recolor=True,
        has_folds=False,
        description_en="11oz studio ceramic mug with cylindrical surface wrap and glossy highlight.",
        description_tr="Silindirik yüzey bükümü ve parlak ışık yansımalı seramik kupa.",
    ),
    "tote": TemplateSpec(
        id="tote",
        name_en="Canvas Tote Bag",
        name_tr="Kanvas Bez Çanta",
        category="Accessories",
        default_quad=((0.28, 0.43), (0.72, 0.43), (0.71, 0.84), (0.29, 0.84)),
        default_curvature=0.0,
        default_color="#EDE6D8",
        supports_recolor=True,
        description_en="Heavyweight cotton canvas tote with stitched handles and weave shading.",
        description_tr="Dikişli saplı ve dokulu kumaş gölgeli kalın kanvas bez çanta.",
    ),
    "poster": TemplateSpec(
        id="poster",
        name_en="Angled Framed Poster",
        name_tr="Açılı Çerçeveli Poster",
        category="Print",
        default_quad=((0.25, 0.17), (0.74, 0.13), (0.78, 0.83), (0.22, 0.87)),
        default_curvature=0.0,
        default_color="#2A2623",
        supports_recolor=True,
        has_folds=False,
        description_en="Gallery wall frame in 3D perspective with matte border and glass sheen.",
        description_tr="3B perspektifte galeri duvar çerçevesi, paspartu ve cam yansıması.",
    ),
    "pillow": TemplateSpec(
        id="pillow",
        name_en="Square Throw Pillow",
        name_tr="Kare Dekoratif Yastık",
        category="Home",
        default_quad=((0.24, 0.24), (0.76, 0.24), (0.76, 0.76), (0.24, 0.76)),
        default_curvature=0.14,
        default_color="#EAE5DC",
        supports_recolor=True,
        description_en="Plush square cushion with radial puff shading and corner creases.",
        description_tr="Yumuşak kabarıklık gölgeli ve köşe kıvrımlı kare dekoratif yastık.",
    ),
}


def _studio_backdrop(size: int) -> np.ndarray:
    """Create a neutral studio cyclorama backdrop (warm subtle radial vignette)."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    nx = (x / size - 0.5) * 2.0
    ny = (y / size - 0.45) * 2.0
    dist = np.sqrt(nx * nx + ny * ny)
    base = np.clip(236.0 - dist * 24.0, 198.0, 240.0)
    rgb = np.stack([base, base - 2.0, base - 6.0], axis=-1)
    return rgb.astype(np.float32)


def _apply_drop_shadow(bg: np.ndarray, mask_img: Image.Image, offset: tuple[int, int], blur_px: int, strength: float) -> np.ndarray:
    size = mask_img.size[0]
    shadow_layer = Image.new("L", (size, size), 0)
    shadow_layer.paste(mask_img, offset)
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(blur_px))
    s = np.asarray(shadow_layer, dtype=np.float32) / 255.0
    factor = 1.0 - s * strength
    return bg * factor[..., None]


def _render_tshirt(size: int) -> TemplateAssets:
    bg = _studio_backdrop(size)
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    s = size

    # Realistic crew-neck t-shirt polygon
    shirt_poly = [
        (0.36 * s, 0.11 * s),  # left collar
        (0.24 * s, 0.15 * s),  # left shoulder
        (0.08 * s, 0.30 * s),  # left sleeve outer top
        (0.16 * s, 0.44 * s),  # left sleeve hem
        (0.26 * s, 0.37 * s),  # left armpit
        (0.25 * s, 0.89 * s),  # left bottom hem
        (0.75 * s, 0.89 * s),  # right bottom hem
        (0.74 * s, 0.37 * s),  # right armpit
        (0.84 * s, 0.44 * s),  # right sleeve hem
        (0.92 * s, 0.30 * s),  # right sleeve outer top
        (0.76 * s, 0.15 * s),  # right shoulder
        (0.64 * s, 0.11 * s),  # right collar
    ]
    draw.polygon(shirt_poly, fill=255)
    # Scoop out neck opening
    draw.ellipse((0.37 * s, 0.06 * s, 0.63 * s, 0.21 * s), fill=0)
    mask = mask.filter(ImageFilter.GaussianBlur(1.2))

    # Placement mask excludes sleeves & collar
    place_mask = Image.new("L", (size, size), 0)
    pdraw = ImageDraw.Draw(place_mask)
    pdraw.rectangle((0.26 * s, 0.21 * s, 0.74 * s, 0.87 * s), fill=255)
    place_arr = np.minimum(np.asarray(mask, dtype=np.uint8), np.asarray(place_mask, dtype=np.uint8))
    placement_mask = Image.fromarray(place_arr, mode="L")

    bg = _apply_drop_shadow(bg, mask, (int(0.012 * s), int(0.022 * s)), int(0.028 * s), 0.24)

    # Fabric fold displacement + shading
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32) / s
    folds = (
        0.5
        + 0.20 * np.sin((xx - 0.5) * 26.0 + yy * 4.5) * np.exp(-((yy - 0.55) ** 2) * 3.0)
        + 0.14 * np.sin((xx - 0.32) * 18.0 - yy * 6.0)
        + 0.08 * np.cos(yy * 20.0 + xx * 8.0)
    )
    disp = np.clip(folds, 0.0, 1.0).astype(np.float32)

    # Subtle torso cylindrical side shading + fold shadow
    side_shade = 1.0 - 0.14 * np.clip(((xx - 0.5) / 0.28) ** 2, 0.0, 1.0)
    fold_shade = 0.88 + 0.12 * disp
    shadow_map = np.clip(side_shade * fold_shade, 0.65, 1.0).astype(np.float32)
    highlight_map = np.clip((disp - 0.62) * 0.55, 0.0, 0.28).astype(np.float32)

    # Compose neutral white cotton shirt onto backdrop
    m = (np.asarray(mask, dtype=np.float32) / 255.0)[..., None]
    shirt_rgb = np.full((s, s, 3), 243.0, dtype=np.float32) * shadow_map[..., None] + highlight_map[..., None] * 25.0
    # Add subtle crew-neck collar rib shading
    collar_ring = Image.new("L", (s, s), 0)
    cdraw = ImageDraw.Draw(collar_ring)
    cdraw.arc((0.36 * s, 0.07 * s, 0.64 * s, 0.225 * s), start=5, end=175, fill=200, width=max(3, int(0.014 * s)))
    collar_ring = collar_ring.filter(ImageFilter.GaussianBlur(1.5))
    c_arr = (np.asarray(collar_ring, dtype=np.float32) / 255.0)[..., None]
    shirt_rgb = shirt_rgb * (1.0 - c_arr * 0.12)

    out = np.clip(bg * (1.0 - m) + shirt_rgb * m, 0, 255).astype(np.uint8)
    return TemplateAssets(
        spec=TEMPLATES["tshirt"],
        base_rgb=Image.fromarray(out, mode="RGB"),
        product_mask=mask,
        placement_mask=placement_mask,
        displacement=disp,
        shadow_map=shadow_map,
        highlight_map=highlight_map,
    )


def _render_mug(size: int) -> TemplateAssets:
    bg = _studio_backdrop(size)
    s = size

    # Mug body + handle masks
    body_mask = Image.new("L", (s, s), 0)
    bdraw = ImageDraw.Draw(body_mask)
    bdraw.rounded_rectangle((0.22 * s, 0.22 * s, 0.69 * s, 0.82 * s), radius=int(0.035 * s), fill=255)
    body_mask = body_mask.filter(ImageFilter.GaussianBlur(1.0))

    full_mask = body_mask.copy()
    hdraw = ImageDraw.Draw(full_mask)
    # Ceramic C-handle on the right side; both ends run into the body
    hdraw.arc((0.55 * s, 0.32 * s, 0.86 * s, 0.72 * s), start=-110, end=110, fill=255, width=max(8, int(0.052 * s)))
    full_mask = full_mask.filter(ImageFilter.GaussianBlur(1.0))

    bg = _apply_drop_shadow(bg, full_mask, (int(0.018 * s), int(0.03 * s)), int(0.032 * s), 0.28)

    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32) / s
    # Cylindrical illumination across mug width (x in [0.22, 0.69])
    cx = (xx - 0.455) / 0.235
    cyl_curve = np.clip(1.0 - 0.30 * (cx ** 2) - 0.12 * cx, 0.58, 1.0)
    # Glossy vertical studio softbox reflection on left-center
    spec = np.exp(-((xx - 0.34) / 0.042) ** 2) * np.clip(1.0 - ((yy - 0.52) / 0.34) ** 4, 0.0, 1.0) * 0.65

    disp = np.full((s, s), 0.5, dtype=np.float32)
    # The handle is a round tube: brightest along its center line, darker towards both edges
    ring = np.sqrt(((xx - 0.705) / 0.155) ** 2 + ((yy - 0.52) / 0.20) ** 2)
    tube = np.clip(0.95 - 0.30 * ((ring - 0.85) / 0.17) ** 2 - 0.10 * (yy - 0.32) / 0.40, 0.58, 1.0)
    shadow_map = np.where(xx > 0.69, tube, cyl_curve).astype(np.float32)
    highlight_map = spec.astype(np.float32)

    m = (np.asarray(full_mask, dtype=np.float32) / 255.0)[..., None]
    mug_rgb = np.full((s, s, 3), 246.0, dtype=np.float32) * shadow_map[..., None] + highlight_map[..., None] * 48.0

    # Rim shading at top of mug
    rim = Image.new("L", (s, s), 0)
    rdraw = ImageDraw.Draw(rim)
    rdraw.ellipse((0.22 * s, 0.20 * s, 0.69 * s, 0.26 * s), fill=220)
    rim = rim.filter(ImageFilter.GaussianBlur(2.0))
    rim_arr = (np.asarray(rim, dtype=np.float32) / 255.0)[..., None]
    mug_rgb = mug_rgb * (1.0 - rim_arr * 0.12)

    out = np.clip(bg * (1.0 - m) + mug_rgb * m, 0, 255).astype(np.uint8)
    return TemplateAssets(
        spec=TEMPLATES["mug"],
        base_rgb=Image.fromarray(out, mode="RGB"),
        product_mask=full_mask,
        placement_mask=body_mask,
        displacement=disp,
        shadow_map=shadow_map,
        highlight_map=highlight_map,
    )


def _render_tote(size: int) -> TemplateAssets:
    bg = _studio_backdrop(size)
    s = size

    body_mask = Image.new("L", (s, s), 0)
    bdraw = ImageDraw.Draw(body_mask)
    bdraw.polygon(
        [(0.23 * s, 0.34 * s), (0.77 * s, 0.34 * s), (0.74 * s, 0.90 * s), (0.26 * s, 0.90 * s)],
        fill=255,
    )
    body_mask = body_mask.filter(ImageFilter.GaussianBlur(1.2))

    full_mask = body_mask.copy()
    sdraw = ImageDraw.Draw(full_mask)
    # Two canvas shoulder straps
    sdraw.arc((0.33 * s, 0.08 * s, 0.67 * s, 0.60 * s), start=180, end=360, fill=255, width=max(8, int(0.038 * s)))
    full_mask = full_mask.filter(ImageFilter.GaussianBlur(1.0))

    bg = _apply_drop_shadow(bg, full_mask, (int(0.015 * s), int(0.025 * s)), int(0.03 * s), 0.25)

    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32) / s
    # Canvas weave micro-texture + soft diagonal creases
    weave = 0.03 * np.sin(xx * s * 1.4) * np.sin(yy * s * 1.4)
    folds = 0.5 + 0.18 * np.sin((xx - 0.5) * 14.0 + yy * 7.0) + 0.10 * np.cos(xx * 22.0) + weave
    disp = np.clip(folds, 0.0, 1.0).astype(np.float32)
    shadow_map = np.clip(0.86 + 0.14 * disp - 0.08 * ((xx - 0.5) / 0.27) ** 2, 0.68, 1.0).astype(np.float32)
    highlight_map = np.clip((disp - 0.64) * 0.45, 0.0, 0.22).astype(np.float32)

    m = (np.asarray(full_mask, dtype=np.float32) / 255.0)[..., None]
    tote_rgb = np.array([237.0, 230.0, 216.0], dtype=np.float32) * shadow_map[..., None] + highlight_map[..., None] * 22.0
    out = np.clip(bg * (1.0 - m) + tote_rgb * m, 0, 255).astype(np.uint8)
    return TemplateAssets(
        spec=TEMPLATES["tote"],
        base_rgb=Image.fromarray(out, mode="RGB"),
        product_mask=full_mask,
        placement_mask=body_mask,
        displacement=disp,
        shadow_map=shadow_map,
        highlight_map=highlight_map,
    )


def _render_poster(size: int) -> TemplateAssets:
    bg = _studio_backdrop(size)
    s = size

    outer_frame = [(0.19 * s, 0.11 * s), (0.79 * s, 0.07 * s), (0.84 * s, 0.89 * s), (0.16 * s, 0.93 * s)]
    inner_mat = [(0.23 * s, 0.15 * s), (0.75 * s, 0.11 * s), (0.80 * s, 0.85 * s), (0.20 * s, 0.89 * s)]
    art_quad = [(0.25 * s, 0.17 * s), (0.74 * s, 0.13 * s), (0.78 * s, 0.83 * s), (0.22 * s, 0.87 * s)]

    def smooth_polygon(points: list[tuple[float, float]]) -> Image.Image:
        # Drawn at double size and reduced, because ImageDraw does not smooth slanted edges
        big = Image.new("L", (2 * s, 2 * s), 0)
        ImageDraw.Draw(big).polygon([(2 * x, 2 * y) for x, y in points], fill=255)
        return big.resize((s, s), Image.Resampling.BOX)

    frame_mask = smooth_polygon(outer_frame)
    mat_mask = smooth_polygon(inner_mat)
    placement_mask = smooth_polygon(art_quad)
    bg = _apply_drop_shadow(bg, frame_mask, (int(0.025 * s), int(0.028 * s)), int(0.032 * s), 0.34)

    # Recolorable mask is the outer frame border only
    recolor_mask = ImageChops.subtract(frame_mask, mat_mask)

    # Render frame + white mat onto backdrop
    canvas = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), mode="RGB")
    canvas.paste((42, 38, 35), mask=frame_mask)
    canvas.paste((246, 244, 240), mask=mat_mask)

    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32) / s
    # Subtle diagonal gallery glass sheen
    sheen = np.exp(-((xx * 0.8 + yy * 0.6 - 0.62) / 0.08) ** 2) * 0.25
    disp = np.full((s, s), 0.5, dtype=np.float32)
    shadow_map = np.full((s, s), 0.98, dtype=np.float32)
    highlight_map = sheen.astype(np.float32)

    return TemplateAssets(
        spec=TEMPLATES["poster"],
        base_rgb=canvas,
        product_mask=recolor_mask,
        placement_mask=placement_mask,
        displacement=disp,
        shadow_map=shadow_map,
        highlight_map=highlight_map,
        recolor_reference=38.5,  # The frame is drawn dark
    )


def _render_pillow(size: int) -> TemplateAssets:
    bg = _studio_backdrop(size)
    s = size

    mask = Image.new("L", (s, s), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0.15 * s, 0.15 * s, 0.85 * s, 0.85 * s), radius=int(0.11 * s), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(1.5))

    bg = _apply_drop_shadow(bg, mask, (int(0.015 * s), int(0.025 * s)), int(0.035 * s), 0.28)

    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32) / s
    dx = (xx - 0.5) / 0.35
    dy = (yy - 0.5) / 0.35
    r2 = np.clip(dx * dx + dy * dy, 0.0, 1.4)
    # Soft pillow puff shading + corner creases
    puff = np.clip(1.0 - 0.24 * (r2 ** 1.2), 0.66, 1.0)
    corner_creases = 0.08 * np.sin(dx * dy * 10.0)
    disp = np.clip(0.5 + 0.22 * (1.0 - r2) + corner_creases, 0.0, 1.0).astype(np.float32)
    shadow_map = np.clip(puff + corner_creases * 0.5, 0.64, 1.0).astype(np.float32)
    highlight_map = np.clip((0.35 - r2) * 0.4, 0.0, 0.22).astype(np.float32)

    m = (np.asarray(mask, dtype=np.float32) / 255.0)[..., None]
    pillow_rgb = np.array([234.0, 229.0, 220.0], dtype=np.float32) * shadow_map[..., None] + highlight_map[..., None] * 26.0
    out = np.clip(bg * (1.0 - m) + pillow_rgb * m, 0, 255).astype(np.uint8)
    return TemplateAssets(
        spec=TEMPLATES["pillow"],
        base_rgb=Image.fromarray(out, mode="RGB"),
        product_mask=mask,
        placement_mask=mask,
        displacement=disp,
        shadow_map=shadow_map,
        highlight_map=highlight_map,
    )


_BUILDERS = {
    "tshirt": _render_tshirt,
    "mug": _render_mug,
    "tote": _render_tote,
    "poster": _render_poster,
    "pillow": _render_pillow,
}


def get_template_assets(template_id: str, size: int = 1000) -> TemplateAssets:
    if template_id not in _BUILDERS:
        raise ValueError(f"Unknown template '{template_id}'. Available: {', '.join(_BUILDERS)}")
    # Previews stay cached; a large render keeps hundreds of megabytes, so only the last one is held.
    return _small_assets(template_id, size) if size <= 1000 else _large_assets(template_id, size)


@lru_cache(maxsize=12)
def _small_assets(template_id: str, size: int) -> TemplateAssets:
    return _BUILDERS[template_id](size)


@lru_cache(maxsize=1)
def _large_assets(template_id: str, size: int) -> TemplateAssets:
    return _BUILDERS[template_id](size)


@lru_cache(maxsize=4)
def create_sample_design(size: int = 800) -> Image.Image:
    """Create a crisp transparent PNG studio emblem so users can test immediately."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = size
    # Outer geometric badge ring
    draw.ellipse((0.08 * s, 0.08 * s, 0.92 * s, 0.92 * s), outline=(28, 25, 23, 255), width=int(0.03 * s))
    draw.ellipse((0.14 * s, 0.14 * s, 0.86 * s, 0.86 * s), outline=(200, 146, 42, 255), width=int(0.014 * s))
    # Mountain + sun geometric graphic
    draw.ellipse((0.55 * s, 0.24 * s, 0.72 * s, 0.41 * s), fill=(200, 146, 42, 255))
    draw.polygon(
        [(0.20 * s, 0.68 * s), (0.43 * s, 0.34 * s), (0.64 * s, 0.68 * s)],
        fill=(31, 53, 82, 255),
    )
    draw.polygon(
        [(0.46 * s, 0.68 * s), (0.65 * s, 0.42 * s), (0.81 * s, 0.68 * s)],
        fill=(181, 86, 62, 245),
    )
    # Clean horizon bar
    draw.rounded_rectangle((0.22 * s, 0.72 * s, 0.78 * s, 0.77 * s), radius=int(0.02 * s), fill=(28, 25, 23, 255))
    return img
