import hashlib
import io
import zipfile

import numpy as np
from PIL import Image

from mockupforge.batch import ORIGINAL_COLOR, run_batch_matrix
from mockupforge.engine import composite_mockup, export_image_bytes, render_size_for
from mockupforge.models import EXPORT_PRESETS, RenderOptions
from mockupforge.templates import TEMPLATES, create_sample_design


def test_high_res_exports_and_dpi_metadata():
    design = create_sample_design(500)
    rendered = composite_mockup("tshirt", design, RenderOptions(canvas_size=1000))

    # Etsy Square PNG 2000x2000 @ 300 DPI
    png_bytes = export_image_bytes(rendered, EXPORT_PRESETS["etsy_square"])
    png_img = Image.open(io.BytesIO(png_bytes))
    assert png_img.size == (2000, 2000)
    assert png_img.format == "PNG"
    dpi = png_img.info.get("dpi")
    assert dpi is not None and abs(dpi[0] - 300) < 2

    # Etsy Listing JPEG 2700x2025 @ 300 DPI
    jpg_bytes = export_image_bytes(rendered, EXPORT_PRESETS["etsy_listing"])
    jpg_img = Image.open(io.BytesIO(jpg_bytes))
    assert jpg_img.size == (2700, 2025)
    assert jpg_img.format == "JPEG"
    assert jpg_img.info.get("dpi") == (300, 300)

    # Shopify Square WEBP 2048x2048
    webp_bytes = export_image_bytes(rendered, EXPORT_PRESETS["shopify_square"])
    webp_img = Image.open(io.BytesIO(webp_bytes))
    assert webp_img.size == (2048, 2048)
    assert webp_img.format == "WEBP"
    assert webp_img.getexif()[0x011A] == 300


def test_exports_are_rendered_in_full_size_and_keep_the_product_whole():
    for preset in EXPORT_PRESETS.values():
        for spec in TEMPLATES.values():
            assert render_size_for(preset, spec, "extend") >= min(preset.width, preset.height)
            assert render_size_for(preset, spec, "crop") >= max(preset.width, preset.height)

    # A 4:3 listing from a square template: extending keeps the hem, cropping cuts it off.
    listing = EXPORT_PRESETS["etsy_listing"]
    rows = np.zeros((900, 900, 3), dtype=np.uint8)
    rows[:20], rows[-20:] = (255, 0, 0), (0, 0, 255)
    for framing, expected in (("extend", True), ("crop", False)):
        out = np.asarray(Image.open(io.BytesIO(export_image_bytes(Image.fromarray(rows), listing, framing))))
        assert out.shape == (2025, 2700, 3)
        assert bool(out[2, 1350, 0] > 200 and out[-3, 1350, 2] > 200) is expected


def test_batch_keeps_designs_with_the_same_name_and_reports_failures():
    art = Image.new("RGBA", (60, 60), (200, 30, 30, 255))

    def broken():
        raise ValueError("bad_image")

    seen = []
    summary, data = run_batch_matrix(
        [("çiçek", art), ("çiçek", art), ("kırık", broken)],
        ["poster"],
        [ORIGINAL_COLOR],
        RenderOptions(),
        EXPORT_PRESETS["web_preview"],
        on_item=lambda s: seen.append(s.completed + s.failed),
    )
    assert (summary.completed, summary.failed, seen) == (2, 1, [1, 2, 3])
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert names == ["çiçek_poster_original.png", "çiçek_poster_original_001.png"]


def test_batch_can_be_stopped():
    done = []
    summary, _ = run_batch_matrix(
        [("a", create_sample_design(200))],
        ["poster", "tote"],
        ["#F3F1EC", "#1F3552"],
        RenderOptions(),
        EXPORT_PRESETS["web_preview"],
        on_item=done.append,
        should_stop=lambda: len(done) == 1,
    )
    assert summary.cancelled and summary.completed == 1 and summary.total == 4


def test_batch_matrix_zip_and_non_destructive_disk_export(tmp_path):
    d1 = create_sample_design(300)
    d2 = Image.new("RGBA", (300, 300), (40, 120, 200, 255))

    # Save d1 on disk and verify its hash never changes
    orig_file = tmp_path / "original.png"
    d1.save(orig_file)
    orig_hash = hashlib.sha256(orig_file.read_bytes()).hexdigest()

    # 2 designs x 2 templates x 2 colors = 8 outputs in ZIP
    summary, zip_bytes = run_batch_matrix(
        designs=[("crest", d1), ("block", d2)],
        template_ids=["tshirt", "mug"],
        colors=["#F3F1EC", "#1F3552"],
        base_options=RenderOptions(canvas_size=500),
        preset=EXPORT_PRESETS["web_preview"],
    )
    assert summary.total == 8
    assert summary.completed == 8
    assert summary.failed == 0
    assert zip_bytes is not None

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names = zf.namelist()
        assert len(names) == 8
        sample_out = Image.open(io.BytesIO(zf.read(names[0])))
        assert sample_out.size == (1000, 1000)

    # Disk export collision safety (running twice auto-suffixes without overwriting)
    out_dir = tmp_path / "out"
    run_batch_matrix([("crest", d1)], ["tote"], ["#EDE6D8"], RenderOptions(), EXPORT_PRESETS["web_preview"], output_dir=out_dir)
    run_batch_matrix([("crest", d1)], ["tote"], ["#EDE6D8"], RenderOptions(), EXPORT_PRESETS["web_preview"], output_dir=out_dir)
    files = sorted(p.name for p in out_dir.iterdir())
    assert len(files) == 2
    assert files[1].endswith("_001.png")

    # Original file remains untouched
    assert hashlib.sha256(orig_file.read_bytes()).hexdigest() == orig_hash
