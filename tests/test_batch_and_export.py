import hashlib
import io
import zipfile
from PIL import Image

from mockupforge.batch import run_batch_matrix
from mockupforge.engine import composite_mockup, export_image_bytes
from mockupforge.models import EXPORT_PRESETS, RenderOptions
from mockupforge.templates import create_sample_design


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
