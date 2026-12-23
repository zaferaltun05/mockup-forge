"""
Templates made from the user's own product photos, and the portable .mfpack format.
Problems a user can cause are raised as ValueError with a short code; server.py has the texts.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import asdict
import io
import json
from lzma import LZMAError
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import threading
from typing import Any
import zipfile
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .engine import validate_quad
from .images import open_image
from .models import QuadPoints, TemplateSpec
from .templates import TEMPLATES, TemplateAssets, get_template_assets

ID_PATTERN = re.compile(r"user-[0-9a-f]{12}")
PACK_FORMAT = "mockupforge-template"
PACK_VERSION = 1
PACK_FILES = ("manifest.json", "base.png", "mask.png", "displacement.png")
MAX_PACK_BYTES = 200 * 1024 * 1024  # Unpacked
WORK_EDGE = 1000  # Folds and lighting are soft, so they are measured on a reduced copy


def default_data_dir() -> Path:
    if os.environ.get("MOCKUPFORGE_DATA_DIR"):
        return Path(os.environ["MOCKUPFORGE_DATA_DIR"])
    if os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "MockupForge"
    return Path.home() / ".local" / "share" / "mockupforge"


def parse_quad(value: Any) -> QuadPoints:
    try:
        quad = tuple((float(x), float(y)) for x, y in value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Corners must be four [x, y] pairs.") from exc
    if len(quad) != 4:
        raise ValueError("Corners must be four [x, y] pairs.")
    validate_quad(quad)  # type: ignore[arg-type]
    return quad  # type: ignore[return-value]


def _clean_manifest(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("The template description is not valid.")
    name = raw.get("name")
    name = re.sub(r"[\x00-\x1f\x7f]+", " ", name).strip()[:60] if isinstance(name, str) else ""
    if not name:
        raise ValueError("name_missing")
    try:
        curvature = float(raw.get("curvature", 0.0))
    except (TypeError, ValueError) as exc:
        raise ValueError("The curvature is not a number.") from exc
    if not math.isfinite(curvature):
        raise ValueError("The curvature is not a number.")
    return {
        "format": PACK_FORMAT,
        "version": PACK_VERSION,
        "name": name,
        "quad": [list(p) for p in parse_quad(raw.get("quad"))],
        "curvature": min(0.6, max(0.0, curvature)),
    }


def _mask_from_image(img: Image.Image, size: tuple[int, int], invert: bool) -> Image.Image:
    """Use the transparency if the picture has any, otherwise its brightness (white = product)."""
    alpha = img.getchannel("A") if img.mode == "RGBA" else None
    mask = alpha if alpha is not None and alpha.getextrema()[0] < 255 else img.convert("L")
    if invert:
        mask = mask.point(lambda v: 255 - v)
    return mask.resize(size, Image.Resampling.LANCZOS)


def _mask_from_polygon(points: Any, size: tuple[int, int]) -> Image.Image:
    try:
        polygon = [(float(x) * size[0], float(y) * size[1]) for x, y in points]
    except (TypeError, ValueError) as exc:
        raise ValueError("The mask outline must be a list of [x, y] pairs.") from exc
    if not 3 <= len(polygon) <= 500 or not all(math.isfinite(v) for p in polygon for v in p):
        raise ValueError("The mask outline needs 3 to 500 points.")
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon(polygon, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(max(size) / 1200))


def _blur(values: np.ndarray, radius: int) -> np.ndarray:
    """Three box blurs, close to a Gaussian, in floating point (Pillow only blurs 8-bit images)."""
    for _ in range(3):
        for axis in (0, 1):
            pad = [(radius + 1, radius) if a == axis else (0, 0) for a in (0, 1)]
            total = np.cumsum(np.pad(values, pad, mode="edge"), axis=axis, dtype=np.float64)
            upper = np.take(total, range(2 * radius + 1, total.shape[axis]), axis=axis)
            lower = np.take(total, range(0, total.shape[axis] - 2 * radius - 1), axis=axis)
            values = ((upper - lower) / (2 * radius + 1)).astype(np.float32)
    return values


def _scaled(values: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    return np.asarray(Image.fromarray(values.astype(np.float32)).resize(size, Image.Resampling.BILINEAR))


class TemplateLibrary:
    """Built-in templates plus the user's own, stored one folder each under <data dir>/templates."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.root = (data_dir or default_data_dir()) / "templates"
        self._lock = threading.RLock()
        self._cache: OrderedDict[tuple[str, int], TemplateAssets] = OrderedDict()

    # --- reading -------------------------------------------------------------------------------

    def specs(self) -> list[TemplateSpec]:
        specs = list(TEMPLATES.values())
        if self.root.is_dir():
            for folder in sorted(self.root.iterdir(), key=lambda p: p.stat().st_mtime):
                if ID_PATTERN.fullmatch(folder.name):
                    try:
                        specs.append(self._read_spec(folder))
                    except (OSError, ValueError):
                        continue  # A damaged folder must not hide the other templates
        return specs

    def spec(self, template_id: str) -> TemplateSpec:
        if template_id in TEMPLATES:
            return TEMPLATES[template_id]
        return self._read_spec(self._folder(template_id))

    def assets(self, template_id: str, size: int) -> TemplateAssets:
        if template_id in TEMPLATES:
            return get_template_assets(template_id, size=size)
        folder = self._folder(template_id)
        key = (template_id, size)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        assets = self._build_assets(folder, size)
        with self._lock:
            self._cache[key] = assets
            while len(self._cache) > 4:
                self._cache.popitem(last=False)
        return assets

    def _folder(self, template_id: str) -> Path:
        folder = self.root / template_id
        if not ID_PATTERN.fullmatch(template_id) or not folder.is_dir():
            raise KeyError(template_id)
        return folder

    def _read_spec(self, folder: Path) -> TemplateSpec:
        manifest = _clean_manifest(json.loads((folder / "manifest.json").read_text(encoding="utf-8")))
        with Image.open(folder / "base.png") as base:
            width, height = base.size
        return TemplateSpec(
            id=folder.name,
            name_en=manifest["name"],
            name_tr=manifest["name"],
            category="Custom",
            default_quad=parse_quad(manifest["quad"]),
            default_curvature=manifest["curvature"],
            default_color="",
            supports_recolor=(folder / "mask.png").is_file(),
            kind="user",
            aspect=width / height,
            max_size=max(width, height),
        )

    def _build_assets(self, folder: Path, size: int) -> TemplateAssets:
        spec = self._read_spec(folder)
        with Image.open(folder / "base.png") as img:
            photo = img.convert("RGB")
        scale = min(1.0, size / max(photo.size))
        out_size = (max(1, round(photo.width * scale)), max(1, round(photo.height * scale)))
        base = photo.resize(out_size, Image.Resampling.LANCZOS)

        mask = Image.new("L", out_size, 255)
        if spec.supports_recolor:
            with Image.open(folder / "mask.png") as img:
                mask = img.convert("L").resize(out_size, Image.Resampling.LANCZOS)

        # Measure folds and light on a reduced copy. Weighting by the mask keeps the background out.
        work_scale = min(1.0, WORK_EDGE / max(photo.size))
        work = (max(1, round(photo.width * work_scale)), max(1, round(photo.height * work_scale)))
        edge = max(work)
        luma = np.asarray(photo.convert("L").resize(work, Image.Resampling.LANCZOS), dtype=np.float32)
        weight = np.asarray(mask.resize(work), dtype=np.float32) / 255.0 + 1e-3

        def smooth(share: float) -> np.ndarray:
            radius = max(1, round(edge * share))
            return _blur(luma * weight, radius) / _blur(weight, radius)

        area = Image.new("L", work, 0)
        ImageDraw.Draw(area).polygon([(x * work[0], y * work[1]) for x, y in spec.default_quad], fill=255)
        inside = (np.asarray(area) > 0) & (weight > 0.5)
        reference = max(24.0, float(np.percentile(luma[inside] if inside.any() else luma, 85)))
        light = smooth(0.002) / reference

        if (folder / "displacement.png").is_file():
            with Image.open(folder / "displacement.png") as img:
                displacement = np.asarray(img.convert("L").resize(out_size), dtype=np.float32) / 255.0
        else:
            relief = (smooth(0.006) - smooth(0.05)) / reference
            displacement = _scaled(np.clip(0.5 + relief * 2.5, 0.0, 1.0), out_size)

        return TemplateAssets(
            spec=spec,
            base_rgb=base,
            product_mask=mask,
            placement_mask=mask,
            displacement=displacement,
            shadow_map=_scaled(np.clip(light, 0.25, 1.0), out_size),
            highlight_map=_scaled(np.clip((light - 1.0) * 0.8, 0.0, 0.4), out_size),
            recolor_reference=reference,
        )

    # --- writing -------------------------------------------------------------------------------

    def create(
        self,
        raw: dict[str, Any],
        photo: Image.Image,
        mask: Image.Image | None = None,
        invert_mask: bool = False,
        mask_polygon: Any = None,
        displacement: Image.Image | None = None,
    ) -> TemplateSpec:
        manifest = _clean_manifest(raw)
        if min(photo.size) < 200:
            raise ValueError("photo_too_small")
        final_mask = None
        if mask is not None:
            final_mask = _mask_from_image(mask, photo.size, invert_mask)
        elif mask_polygon:
            final_mask = _mask_from_polygon(mask_polygon, photo.size)
        if final_mask is not None and final_mask.getextrema()[1] < 128:
            raise ValueError("mask_empty")

        template_id = f"user-{secrets.token_hex(6)}"
        self.root.mkdir(parents=True, exist_ok=True)
        # Written aside first, so a crash cannot leave half a template in the library.
        partial = self.root / f"{template_id}.partial"
        partial.mkdir()
        try:
            opaque = Image.new("RGB", photo.size, (255, 255, 255))
            opaque.paste(photo, mask=photo.getchannel("A") if photo.mode == "RGBA" else None)
            opaque.save(partial / "base.png")
            if final_mask is not None:
                final_mask.save(partial / "mask.png")
            if displacement is not None:
                displacement.convert("L").save(partial / "displacement.png")
            text = json.dumps(manifest, ensure_ascii=False, indent=2)
            (partial / "manifest.json").write_text(text, encoding="utf-8")
            partial.rename(self.root / template_id)
        except BaseException:
            shutil.rmtree(partial, ignore_errors=True)
            raise
        return self.spec(template_id)

    def delete(self, template_id: str) -> None:
        shutil.rmtree(self._folder(template_id))
        with self._lock:
            for key in [k for k in self._cache if k[0] == template_id]:
                del self._cache[key]

    def export_pack(self, template_id: str) -> bytes:
        folder = self._folder(template_id)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
            for name in PACK_FILES:
                if (folder / name).is_file():
                    zf.write(folder / name, arcname=name)
        return buf.getvalue()

    def import_pack(self, data: bytes) -> TemplateSpec:
        """
        Nothing is unpacked to disk: known names are read into memory, checked and saved again.
        """
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                infos = {info.filename: info for info in zf.infolist()}
                if len(infos) != len(zf.infolist()) or not set(infos) <= set(PACK_FILES):
                    raise ValueError("bad_pack")
                if not {"manifest.json", "base.png"} <= set(infos):
                    raise ValueError("bad_pack")
                if sum(info.file_size for info in infos.values()) > MAX_PACK_BYTES:
                    raise ValueError("pack_too_large")
                files = {name: zf.read(info) for name, info in infos.items()}
        # Damaged data is reported by zipfile or by the decompressor of the entry (zlib, bz2 as OSError, lzma).
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, zlib.error, LZMAError) as exc:
            raise ValueError("bad_pack") from exc
        try:
            manifest = json.loads(files["manifest.json"].decode("utf-8"))
        except (ValueError, RecursionError) as exc:
            raise ValueError("bad_pack") from exc
        if not isinstance(manifest, dict) or manifest.get("format") != PACK_FORMAT:
            raise ValueError("bad_pack")
        if manifest.get("version") != PACK_VERSION:
            raise ValueError("pack_version")
        images = {name: open_image(content) for name, content in files.items() if name != "manifest.json"}
        return self.create(
            manifest, images["base.png"], images.get("mask.png"), displacement=images.get("displacement.png")
        )


def spec_to_json(spec: TemplateSpec) -> dict[str, Any]:
    return asdict(spec)
