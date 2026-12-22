from __future__ import annotations

import base64
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from PIL import Image

from . import __version__
from .batch import run_batch_matrix
from .engine import composite_mockup, export_image_bytes
from .models import COLOR_SWATCHES, EXPORT_PRESETS, ExportPreset, QuadPoints, RenderOptions
from .templates import TEMPLATES, create_sample_design, get_template_assets

WEB_DIR = Path(__file__).resolve().parent / "web"
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
MAX_BODY_BYTES = 25 * 1024 * 1024  # 25 MB per request


def _decode_data_url_image(data_str: str | None) -> Image.Image:
    if not data_str:
        return create_sample_design(800)
    raw_b64 = data_str.split(",", 1)[1] if "," in data_str else data_str
    raw = base64.b64decode(raw_b64)
    img = Image.open(io.BytesIO(raw))
    img.load()
    if img.width * img.height > 150_000_000:
        raise ValueError("Input image exceeds 150 megapixel safety ceiling.")
    return img.convert("RGBA")


def _parse_render_options(payload: dict[str, Any], default_size: int = 800) -> RenderOptions:
    raw_quad = payload.get("quad")
    quad: QuadPoints | None = None
    if isinstance(raw_quad, list) and len(raw_quad) == 4:
        pts = tuple((float(p[0]), float(p[1])) for p in raw_quad)
        quad = pts  # type: ignore[assignment]

    curvature_val = payload.get("curvature")
    curvature = float(curvature_val) if curvature_val is not None else None

    return RenderOptions(
        quad=quad,
        fit=str(payload.get("fit", "contain")),  # type: ignore[arg-type]
        align_x=str(payload.get("align_x", "center")),  # type: ignore[arg-type]
        align_y=str(payload.get("align_y", "center")),  # type: ignore[arg-type]
        scale=float(payload.get("scale", 0.88)),
        rotation_deg=float(payload.get("rotation_deg", 0.0)),
        offset_x=float(payload.get("offset_x", 0.0)),
        offset_y=float(payload.get("offset_y", 0.0)),
        curvature=curvature,
        displacement_strength=float(payload.get("displacement_strength", 8.0)),
        shadow_opacity=float(payload.get("shadow_opacity", 0.55)),
        highlight_opacity=float(payload.get("highlight_opacity", 0.30)),
        design_opacity=float(payload.get("design_opacity", 1.0)),
        product_color=payload.get("product_color") or None,
        canvas_size=min(2400, max(400, int(payload.get("canvas_size", default_size)))),
    )


class MockupForgeHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("MOCKUPFORGE_QUIET") != "1":
            super().log_message(format, *args)

    def _send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, content_type: str, data: bytes, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_BODY_BYTES:
            raise ValueError("Request body exceeds 25 MB limit.")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/meta":
            self._send_json(
                HTTPStatus.OK,
                {
                    "version": __version__,
                    "templates": [asdict(t) for t in TEMPLATES.values()],
                    "presets": [asdict(p) for p in EXPORT_PRESETS.values()],
                    "swatches": COLOR_SWATCHES,
                },
            )
            return

        if path.startswith("/api/template/") and path.endswith("/thumb"):
            tid = path[len("/api/template/") : -len("/thumb")].strip("/")
            if tid not in TEMPLATES:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Template not found"})
                return
            assets = get_template_assets(tid, size=360)
            buf = io.BytesIO()
            assets.base_rgb.save(buf, format="PNG")
            self._send_bytes(HTTPStatus.OK, "image/png", buf.getvalue())
            return

        if path in ("/logo.svg", "/icon.svg"):
            asset_file = ASSETS_DIR / path.lstrip("/")
            if asset_file.exists():
                self._send_bytes(HTTPStatus.OK, "image/svg+xml", asset_file.read_bytes())
                return

        # Serve static web UI files
        rel = "index.html" if path == "/" else path.lstrip("/")
        candidate = (WEB_DIR / rel).resolve()
        if str(candidate).startswith(str(WEB_DIR.resolve())) and candidate.is_file():
            ctype, _ = mimetypes.guess_type(str(candidate))
            self._send_bytes(HTTPStatus.OK, ctype or "application/octet-stream", candidate.read_bytes())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            payload = self._read_json()

            if path == "/api/render":
                tid = str(payload.get("template_id", "tshirt"))
                opts = _parse_render_options(payload, default_size=800)
                design = _decode_data_url_image(payload.get("design_b64"))

                rendered = composite_mockup(tid, design, opts)
                before_img = composite_mockup(tid, None, opts)

                out_buf = io.BytesIO()
                rendered.save(out_buf, format="PNG")
                bef_buf = io.BytesIO()
                before_img.save(bef_buf, format="PNG")

                self._send_json(
                    HTTPStatus.OK,
                    {
                        "image_b64": "data:image/png;base64," + base64.b64encode(out_buf.getvalue()).decode("ascii"),
                        "before_b64": "data:image/png;base64," + base64.b64encode(bef_buf.getvalue()).decode("ascii"),
                        "width": rendered.width,
                        "height": rendered.height,
                    },
                )
                return

            if path == "/api/export":
                tid = str(payload.get("template_id", "tshirt"))
                preset_id = str(payload.get("preset_id", "etsy_square"))
                preset = EXPORT_PRESETS.get(preset_id, EXPORT_PRESETS["etsy_square"])
                if payload.get("custom_width") and payload.get("custom_height"):
                    preset = ExportPreset(
                        id="custom",
                        name="Custom",
                        platform="Custom",
                        width=max(200, min(6000, int(payload["custom_width"]))),
                        height=max(200, min(6000, int(payload["custom_height"]))),
                        dpi=max(72, min(600, int(payload.get("dpi", 300)))),
                        format=str(payload.get("format", "PNG")).upper(),  # type: ignore[arg-type]
                        quality=max(10, min(100, int(payload.get("quality", 92)))),
                    )
                opts = _parse_render_options(payload, default_size=min(2000, max(1000, max(preset.width, preset.height) // 2)))
                design = _decode_data_url_image(payload.get("design_b64"))
                rendered = composite_mockup(tid, design, opts)
                encoded = export_image_bytes(rendered, preset)
                ext = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[preset.format.upper()]
                ctype = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}[preset.format.upper()]
                self._send_bytes(HTTPStatus.OK, ctype, encoded, filename=f"mockupforge-{tid}-{preset.width}x{preset.height}.{ext}")
                return

            if path == "/api/batch":
                raw_designs = payload.get("designs") or []
                designs: list[tuple[str, Image.Image]] = []
                if not raw_designs:
                    designs.append(("sample-emblem", create_sample_design(800)))
                else:
                    for idx, item in enumerate(raw_designs):
                        name = str(item.get("name") or f"design-{idx + 1}")
                        img = _decode_data_url_image(item.get("data_b64"))
                        designs.append((name, img))

                template_ids = [str(t) for t in (payload.get("template_ids") or ["tshirt"])]
                colors = [str(c) for c in (payload.get("colors") or ["#F3F1EC"])]
                preset_id = str(payload.get("preset_id", "web_preview"))
                preset = EXPORT_PRESETS.get(preset_id, EXPORT_PRESETS["web_preview"])
                opts = _parse_render_options(payload, default_size=1000)

                summary, zip_bytes = run_batch_matrix(designs, template_ids, colors, opts, preset)
                if zip_bytes is None:
                    raise RuntimeError("Batch archive generation failed.")
                self._send_bytes(
                    HTTPStatus.OK,
                    "application/zip",
                    zip_bytes,
                    filename=f"mockupforge-batch-{summary.completed}-files.zip",
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})


def create_server(host: str = "127.0.0.1", port: int = 47850) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), MockupForgeHandler)


def main() -> None:
    host = os.environ.get("MOCKUPFORGE_HOST", "127.0.0.1")
    port = int(os.environ.get("MOCKUPFORGE_PORT", "47850"))
    server = create_server(host, port)
    print(f"MockupForge Studio running at http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
