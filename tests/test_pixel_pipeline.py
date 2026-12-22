import numpy as np
import pytest
from PIL import Image, ImageDraw

from mockupforge.engine import (
    apply_cylindrical_warp,
    apply_displacement_map,
    apply_perspective_warp,
    composite_mockup,
    prepare_design_canvas,
    recolor_product,
    validate_quad,
)
from mockupforge.models import ArtLayer, RenderOptions
from mockupforge.templates import TEMPLATES, create_sample_design, get_template_assets


def _make_quadrant_design(size: int = 200) -> Image.Image:
    """Four-quadrant opaque design: TL=Red, TR=Green, BR=Blue, BL=Yellow."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)
    half = size // 2
    draw.rectangle((0, 0, half - 1, half - 1), fill=(255, 0, 0, 255))
    draw.rectangle((half, 0, size - 1, half - 1), fill=(0, 255, 0, 255))
    draw.rectangle((half, half, size - 1, size - 1), fill=(0, 0, 255, 255))
    draw.rectangle((0, half, half - 1, size - 1), fill=(255, 255, 0, 255))
    return img


def test_perspective_homography_maps_four_corners_accurately():
    design = _make_quadrant_design(200)
    # Angled trapezoid inside a 400x400 canvas
    quad_px = [(80.0, 60.0), (310.0, 90.0), (340.0, 330.0), (50.0, 300.0)]
    warped = apply_perspective_warp(design, (400, 400), quad_px)
    arr = np.asarray(warped)

    # Outside the trapezoid must remain fully transparent
    assert arr[10, 10, 3] == 0
    assert arr[390, 390, 3] == 0

    # Sample safely inside each quadrant of the warped trapezoid
    tl = arr[100, 115]  # Red
    tr = arr[125, 275]  # Green
    br = arr[290, 295]  # Blue
    bl = arr[265, 95]   # Yellow

    assert tl[0] > 220 and tl[1] < 30 and tl[2] < 30 and tl[3] > 240
    assert tr[1] > 220 and tr[0] < 30 and tr[2] < 30 and tr[3] > 240
    assert br[2] > 220 and br[0] < 30 and br[1] < 30 and br[3] > 240
    assert bl[0] > 220 and bl[1] > 220 and bl[2] < 30 and bl[3] > 240


def test_png_transparency_preserved_on_composite():
    # Ring design with a fully transparent center hole
    ring = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ring)
    draw.rectangle((0, 0, 299, 299), fill=(220, 30, 30, 255))
    draw.rectangle((90, 90, 210, 210), fill=(0, 0, 0, 0))

    opts = RenderOptions(
        canvas_size=600,
        displacement_strength=0.0,
        shadow_opacity=0.0,
        highlight_opacity=0.0,
        scale=1.0,
    )
    blank = np.asarray(composite_mockup("tshirt", None, opts))
    placed = np.asarray(composite_mockup("tshirt", ring, opts))

    # Center of chest (0.50, 0.495) falls inside transparent hole -> must match blank base
    cy, cx = int(600 * 0.495), int(600 * 0.50)
    assert np.allclose(placed[cy, cx], blank[cy, cx], atol=2)

    # Upper-left of square ring inside chest placement (0.37, 0.35) falls on opaque red ring -> strong red shift
    ry, rx = int(600 * 0.35), int(600 * 0.37)
    assert int(placed[ry, rx, 0]) > 180 and int(placed[ry, rx, 1]) < 60


def test_alignment_and_scale_pixel_positions():
    dot = Image.new("RGBA", (100, 100), (255, 0, 0, 255))

    left_img = np.asarray(prepare_design_canvas(dot, 200, 200, align_x="left", scale=0.4))
    right_img = np.asarray(prepare_design_canvas(dot, 200, 200, align_x="right", scale=0.4))
    large_img = np.asarray(prepare_design_canvas(dot, 200, 200, align_x="center", scale=0.9))

    left_xs = np.where(left_img[..., 3] > 128)[1]
    right_xs = np.where(right_img[..., 3] > 128)[1]

    assert left_xs.mean() < 60
    assert right_xs.mean() > 140
    assert (large_img[..., 3] > 128).sum() > (left_img[..., 3] > 128).sum() * 4


def test_cylindrical_warp_bows_center_downward():
    # Horizontal white bar across the middle of a 200x200 transparent canvas
    bar = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(bar).rectangle((10, 95, 189, 105), fill=(255, 255, 255, 255))

    warped = np.asarray(apply_cylindrical_warp(bar, curvature=0.45))
    center_ys = np.where(warped[:, 100, 3] > 128)[0]
    edge_ys = np.where(warped[:, 25, 3] > 128)[0]

    assert len(center_ys) > 0 and len(edge_ys) > 0
    # Center bows downward (larger Y) compared to edges
    assert center_ys.mean() > edge_ys.mean() + 4.0


def test_displacement_map_shifts_pixels_proportionally():
    stripe = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
    ImageDraw.Draw(stripe).rectangle((58, 10, 62, 110), fill=(0, 200, 255, 255))

    # Constant displacement = 1.0 -> delta = +strength_px in map_x (shifts content left by strength)
    disp = np.full((120, 120), 1.0, dtype=np.float32)
    shifted = np.asarray(apply_displacement_map(stripe, disp, strength_px=10.0))
    orig = np.asarray(stripe)

    orig_cx = np.where(orig[60, :, 3] > 128)[0].mean()
    shifted_cx = np.where(shifted[60, :, 3] > 128)[0].mean()
    assert abs((orig_cx - shifted_cx) - 10.0) < 1.5


def test_luminance_preserving_recolor_leaves_background_untouched():
    assets = get_template_assets("tshirt", size=500)
    recolored = recolor_product(assets.base_rgb, assets.product_mask, "#1F3552")

    orig_arr = np.asarray(assets.base_rgb)
    rec_arr = np.asarray(recolored)

    # Background corners (mask == 0) must be byte-for-byte identical
    assert np.array_equal(orig_arr[10, 10], rec_arr[10, 10])
    assert np.array_equal(orig_arr[490, 490], rec_arr[490, 490])

    # Center torso (mask == 255) must shift to navy blue (B > R) while keeping fold texture variance
    torso_patch = rec_arr[200:320, 180:320]
    assert torso_patch[..., 2].mean() > torso_patch[..., 0].mean() + 25
    assert torso_patch.std() > 1.5


def test_all_five_product_templates_composite_cleanly():
    sample = create_sample_design(400)
    for tid in TEMPLATES:
        opts = RenderOptions(canvas_size=500)
        blank = np.asarray(composite_mockup(tid, None, opts), dtype=np.int16)
        rendered = np.asarray(composite_mockup(tid, sample, opts), dtype=np.int16)
        assert rendered.shape == (500, 500, 3)
        # Design must visibly alter a substantial number of pixels on every template
        diff_pixels = (np.abs(rendered - blank).sum(axis=-1) > 15).sum()
        assert diff_pixels > 2000, f"Template {tid} showed too few changed pixels ({diff_pixels})"


def test_every_template_takes_on_the_chosen_color():
    for tid in TEMPLATES:
        assets = get_template_assets(tid, size=400)
        out = np.asarray(recolor_product(assets.base_rgb, assets.product_mask, "#B5563E", assets.recolor_reference))
        inside = out[np.asarray(assets.product_mask) == 255].astype(float)
        assert abs(np.median(inside[:, 0]) - 0xB5) < 45, f"{tid} does not show the color"


def test_large_scale_and_shift_never_leave_the_surface_or_fail():
    dot = Image.new("RGBA", (50, 50), (255, 0, 0, 255))
    big = np.asarray(prepare_design_canvas(dot, 200, 100, fit="cover", scale=2.5))
    assert big.shape == (100, 200, 4) and big[..., 3].min() == 255
    away = np.asarray(prepare_design_canvas(dot, 200, 100, scale=0.2, offset_x=-1.0))
    assert away[..., 3].max() == 0


def test_soft_edges_are_not_darkened():
    white = Image.new("RGBA", (120, 120), (0, 0, 0, 0))  # Transparent pixels are black, as in most PNG files
    ImageDraw.Draw(white).rectangle((30, 30, 89, 89), fill=(255, 255, 255, 255))
    moved = np.asarray(apply_displacement_map(white, np.full((120, 120), 0.7, dtype=np.float32), strength_px=3.7))
    visible = moved[moved[..., 3] > 20]
    assert (visible[:, 3] < 250).any() and visible[:, :3].min() > 240


def test_layers_are_drawn_in_order_with_visibility_and_opacity():
    red, blue = (Image.new("RGBA", (50, 50), c) for c in ((255, 0, 0, 255), (0, 0, 255, 255)))
    opts = RenderOptions(canvas_size=300, shadow_opacity=0, highlight_opacity=0, displacement_strength=0)

    def center(*layers):
        return np.asarray(composite_mockup("poster", list(layers), opts))[150, 150].astype(int)

    assert center(ArtLayer(red), ArtLayer(blue))[2] > 240
    assert center(ArtLayer(blue), ArtLayer(red))[0] > 240
    assert center(ArtLayer(red), ArtLayer(blue, visible=False))[0] > 240
    mixed = center(ArtLayer(red), ArtLayer(blue, opacity=0.5))
    assert 110 < mixed[0] < 145 and 110 < mixed[2] < 145


@pytest.mark.parametrize(
    "quad",
    [
        ((0.0, 0.0), (0.1, 0.1), (0.2, 0.2), (0.3, 0.3)),  # On one line
        ((0.3, 0.3), (0.7, 0.7), (0.7, 0.3), (0.3, 0.7)),  # Crossed
        ((0.7, 0.3), (0.3, 0.3), (0.3, 0.7), (0.7, 0.7)),  # Mirrored
        ((0.3, 0.3), (0.7, 0.3), (0.4, 0.4), (0.3, 0.7)),  # Dented
        ((float("nan"), 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
        ((-1e9, 0.0), (1e9, 0.0), (1e9, 1.0), (0.0, 1.0)),
    ],
)
def test_impossible_corners_are_refused(quad):
    with pytest.raises(ValueError):
        validate_quad(quad)
