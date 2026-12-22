from __future__ import annotations

import io
from pathlib import Path
import re
import zipfile
from PIL import Image

from .engine import composite_mockup, export_image_bytes
from .models import BatchItemResult, BatchSummary, ExportPreset, RenderOptions


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", value.strip()).strip("-")
    return cleaned or "item"


def run_batch_matrix(
    designs: list[tuple[str, Image.Image]],
    template_ids: list[str],
    colors: list[str],
    base_options: RenderOptions,
    preset: ExportPreset,
    output_dir: Path | None = None,
) -> tuple[BatchSummary, bytes | None]:
    """
    Generate N designs x M templates x K colors non-destructively.
    If output_dir is provided, writes files there (auto-suffixing collisions).
    Otherwise returns an in-memory ZIP archive bytes alongside the summary.
    """
    ext = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[preset.format.upper()]
    summary = BatchSummary(total=len(designs) * len(template_ids) * len(colors), completed=0, failed=0)

    zip_buf: io.BytesIO | None = None
    zf: zipfile.ZipFile | None = None
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
    else:
        zip_buf = io.BytesIO()
        zf = zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED)

    try:
        for design_name, design_img in designs:
            for template_id in template_ids:
                for color_hex in colors:
                    color_tag = _slugify(color_hex.lstrip("#"))
                    base_name = f"{_slugify(design_name)}_{_slugify(template_id)}_{color_tag}"
                    filename = f"{base_name}.{ext}"
                    try:
                        opts = RenderOptions(
                            quad=base_options.quad,
                            fit=base_options.fit,
                            align_x=base_options.align_x,
                            align_y=base_options.align_y,
                            scale=base_options.scale,
                            rotation_deg=base_options.rotation_deg,
                            offset_x=base_options.offset_x,
                            offset_y=base_options.offset_y,
                            curvature=base_options.curvature,
                            displacement_strength=base_options.displacement_strength,
                            shadow_opacity=base_options.shadow_opacity,
                            highlight_opacity=base_options.highlight_opacity,
                            design_opacity=base_options.design_opacity,
                            product_color=color_hex,
                            canvas_size=min(1600, max(1000, max(preset.width, preset.height) // 2)),
                        )
                        rendered = composite_mockup(template_id, design_img, opts)
                        encoded = export_image_bytes(rendered, preset)

                        if output_dir is not None:
                            target = output_dir / filename
                            counter = 1
                            while target.exists():
                                target = output_dir / f"{base_name}_{counter:03d}.{ext}"
                                counter += 1
                            target.write_bytes(encoded)
                            filename = target.name
                        elif zf is not None:
                            zf.writestr(filename, encoded)

                        summary.completed += 1
                        summary.items.append(
                            BatchItemResult(
                                filename=filename,
                                design_name=design_name,
                                template_id=template_id,
                                color_hex=color_hex,
                                width=preset.width,
                                height=preset.height,
                                size_bytes=len(encoded),
                                ok=True,
                            )
                        )
                    except Exception as exc:
                        summary.failed += 1
                        summary.items.append(
                            BatchItemResult(
                                filename=filename,
                                design_name=design_name,
                                template_id=template_id,
                                color_hex=color_hex,
                                width=preset.width,
                                height=preset.height,
                                size_bytes=0,
                                ok=False,
                                error=str(exc),
                            )
                        )
    finally:
        if zf is not None:
            zf.close()

    return summary, (zip_buf.getvalue() if zip_buf is not None else None)
