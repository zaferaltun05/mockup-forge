from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
import io
from pathlib import Path
import re
from typing import IO, Any, Callable
import zipfile

from PIL import Image

from .engine import composite_mockup, export_image_bytes, render_size_for, resolve_framing
from .library import TemplateLibrary
from .models import BatchItemResult, BatchSummary, ExportPreset, RenderOptions

EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
ORIGINAL_COLOR = "original"

Design = Image.Image | Callable[[], Image.Image]  # A function is called when the picture is needed


def _slugify(value: str) -> str:
    """Safe file name part. Letters of every language are kept."""
    return re.sub(r"[^\w-]+", "-", value.strip()).strip("-_")[:60] or "item"


def plan_batch(
    designs: list[tuple[str, Design]], template_ids: list[str], colors: list[str], library: TemplateLibrary
) -> list[tuple[str, str, Design, str]]:
    """
    List every output as (template, design name, design, color). Grouped by template, so its large
    base image is built once. A template without a product mask has one color: its own.
    """
    plan = []
    for template_id in dict.fromkeys(template_ids):
        try:
            recolorable = library.spec(template_id).supports_recolor
        except KeyError:
            recolorable = True  # Reported for each output while rendering
        for name, design in designs:
            for color in dict.fromkeys(colors if recolorable else [ORIGINAL_COLOR]):
                plan.append((template_id, name, design, color))
    return plan


def run_batch_matrix(
    designs: list[tuple[str, Design]],
    template_ids: list[str],
    colors: list[str],
    base_options: RenderOptions,
    preset: ExportPreset,
    output_dir: Path | None = None,
    *,
    zip_target: IO[bytes] | None = None,
    framing: str = "auto",
    library: TemplateLibrary | None = None,
    on_item: Callable[[BatchSummary], None] | None = None,
    should_stop: Callable[[], bool] = lambda: False,
    gate: Any = None,
) -> tuple[BatchSummary, bytes | None]:
    """
    Generate N designs x M templates x K colors non-destructively.
    Writes to output_dir if given (never over an existing file), to zip_target if given,
    otherwise returns the ZIP as bytes. One failed output does not stop the others.
    `gate` is a lock held while one output is rendered, so other work can take turns.
    """
    library = library or TemplateLibrary()
    ext = EXTENSIONS[preset.format.upper()]
    plan = plan_batch(designs, template_ids, colors, library)
    summary = BatchSummary(total=len(plan), completed=0, failed=0)
    used: set[str] = set()

    memory = io.BytesIO() if output_dir is None and zip_target is None else None
    archive = None
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
    else:
        # The images are compressed already, so the archive only stores them.
        archive = zipfile.ZipFile(zip_target or memory, "w", compression=zipfile.ZIP_STORED)

    def unique(base_name: str) -> str:
        name, counter = f"{base_name}.{ext}", 1
        while name.lower() in used or (output_dir is not None and (output_dir / name).exists()):
            name = f"{base_name}_{counter:03d}.{ext}"
            counter += 1
        used.add(name.lower())
        return name

    try:
        for template_id, design_name, design, color in plan:
            if should_stop():
                summary.cancelled = True
                break
            tag = _slugify(color.lstrip("#"))
            filename = unique(f"{_slugify(design_name)}_{_slugify(template_id)}_{tag}")
            item = BatchItemResult(filename, design_name, template_id, color, preset.width, preset.height, 0)
            try:
                try:
                    spec = library.spec(template_id)
                except KeyError:
                    raise ValueError(f"Unknown template '{template_id}'.") from None
                frame = resolve_framing(framing, spec)
                size = render_size_for(preset, spec, frame)
                options = replace(
                    base_options, product_color=None if color == ORIGINAL_COLOR else color, canvas_size=size
                )
                image = design() if callable(design) else design
                with gate or nullcontext():
                    rendered = composite_mockup(library.assets(template_id, size), image, options)
                    encoded = export_image_bytes(rendered, preset, frame)
                if output_dir is not None:
                    with open(output_dir / filename, "xb") as fh:  # "x" refuses to overwrite
                        fh.write(encoded)
                else:
                    archive.writestr(filename, encoded)
                item.size_bytes = len(encoded)
                summary.completed += 1
            except Exception as exc:
                item.ok, item.error = False, str(exc)
                summary.failed += 1
            summary.items.append(item)
            if on_item:
                on_item(summary)
    finally:
        if archive is not None:
            archive.close()

    return summary, (memory.getvalue() if memory is not None else None)
