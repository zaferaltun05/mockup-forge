from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Point2D = tuple[float, float]
QuadPoints = tuple[Point2D, Point2D, Point2D, Point2D]  # TL, TR, BR, BL (normalized 0..1)


@dataclass(frozen=True)
class ExportPreset:
    id: str
    name: str
    platform: str
    width: int
    height: int
    dpi: int
    format: Literal["PNG", "JPEG", "WEBP"]
    quality: int = 92


@dataclass
class RenderOptions:
    quad: QuadPoints | None = None  # Normalized TL, TR, BR, BL; None uses template default
    fit: Literal["contain", "cover", "stretch"] = "contain"
    align_x: Literal["left", "center", "right"] = "center"
    align_y: Literal["top", "center", "bottom"] = "center"
    scale: float = 0.88
    rotation_deg: float = 0.0
    offset_x: float = 0.0  # -0.5 .. 0.5 of placement box
    offset_y: float = 0.0  # -0.5 .. 0.5 of placement box
    curvature: float | None = None  # None uses template default (e.g., 0.32 for mug)
    displacement_strength: float = 8.0  # pixels at 1200px reference
    shadow_opacity: float = 0.55  # 0..1
    highlight_opacity: float = 0.30  # 0..1
    design_opacity: float = 1.0  # 0..1
    product_color: str | None = None  # Hex e.g. "#1E3A5F" or None for template default
    canvas_size: int = 1000  # Long edge of the render in pixels, before the preset resize


@dataclass
class ArtLayer:
    """One artwork on the placement surface. Layers are drawn in list order, first at the bottom."""

    image: Any  # PIL.Image.Image; untyped so this module stays free of imaging imports
    fit: Literal["contain", "cover", "stretch"] = "contain"
    align_x: Literal["left", "center", "right"] = "center"
    align_y: Literal["top", "center", "bottom"] = "center"
    scale: float = 0.88
    rotation_deg: float = 0.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    opacity: float = 1.0
    visible: bool = True


@dataclass
class TemplateSpec:
    id: str
    name_en: str
    name_tr: str
    category: str
    default_quad: QuadPoints
    default_curvature: float
    default_color: str
    supports_recolor: bool = True
    description_en: str = ""
    description_tr: str = ""
    kind: Literal["builtin", "user"] = "builtin"
    has_folds: bool = True  # False: the displacement control has nothing to act on
    aspect: float = 1.0  # width / height
    max_size: int = 3000  # Long edge that can be rendered without upscaling


@dataclass
class BatchItemResult:
    filename: str
    design_name: str
    template_id: str
    color_hex: str
    width: int
    height: int
    size_bytes: int
    ok: bool = True
    error: str | None = None


@dataclass
class BatchSummary:
    total: int
    completed: int
    failed: int
    cancelled: bool = False
    items: list[BatchItemResult] = field(default_factory=list)


EXPORT_PRESETS: dict[str, ExportPreset] = {
    "etsy_listing": ExportPreset(
        id="etsy_listing",
        name="Etsy Listing (2700×2025 · 4:3)",
        platform="Etsy",
        width=2700,
        height=2025,
        dpi=300,
        format="JPEG",
        quality=92,
    ),
    "etsy_square": ExportPreset(
        id="etsy_square",
        name="Etsy Square (2000×2000)",
        platform="Etsy",
        width=2000,
        height=2000,
        dpi=300,
        format="PNG",
        quality=95,
    ),
    "shopify_square": ExportPreset(
        id="shopify_square",
        name="Shopify Product (2048×2048)",
        platform="Shopify",
        width=2048,
        height=2048,
        dpi=300,
        format="WEBP",
        quality=92,
    ),
    "shopify_portrait": ExportPreset(
        id="shopify_portrait",
        name="Shopify Portrait (1600×2000)",
        platform="Shopify",
        width=1600,
        height=2000,
        dpi=300,
        format="JPEG",
        quality=92,
    ),
    "studio_square": ExportPreset(
        id="studio_square",
        name="Studio Square (3000×3000)",
        platform="Studio",
        width=3000,
        height=3000,
        dpi=300,
        format="PNG",
        quality=100,
    ),
    "web_preview": ExportPreset(
        id="web_preview",
        name="Fast Web Preview (1000×1000)",
        platform="Web",
        width=1000,
        height=1000,
        dpi=72,
        format="PNG",
        quality=90,
    ),
}

COLOR_SWATCHES: list[dict[str, str]] = [
    {"name_en": "Alabaster White", "name_tr": "Kaymak Beyazı", "hex": "#F3F1EC"},
    {"name_en": "Obsidian Black", "name_tr": "Obsidyen Siyahı", "hex": "#23252A"},
    {"name_en": "Heather Slate", "name_tr": "Kırçıllı Gri", "hex": "#8D949E"},
    {"name_en": "Navy Ink", "name_tr": "Lacivert", "hex": "#1F3552"},
    {"name_en": "Forest Sage", "name_tr": "Orman Yeşili", "hex": "#3B5947"},
    {"name_en": "Terracotta Clay", "name_tr": "Kiremit", "hex": "#B5563E"},
    {"name_en": "Studio Ochre", "name_tr": "Hardal", "hex": "#C8922A"},
    {"name_en": "Dusty Rose", "name_tr": "Gül Kurusu", "hex": "#C08289"},
]
