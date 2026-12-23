from __future__ import annotations

import argparse
import base64
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import threading
import traceback
from typing import Any
from urllib.parse import quote, unquote, urlsplit
import webbrowser

from PIL import Image

from . import __version__
from .batch import EXTENSIONS, ORIGINAL_COLOR, plan_batch, run_batch_matrix
from .engine import composite_mockup, export_image_bytes, parse_hex_color, render_size_for, resolve_framing
from .jobs import AssetStore, JobManager
from .library import TemplateLibrary, parse_quad, spec_to_json
from .models import COLOR_SWATCHES, EXPORT_PRESETS, ArtLayer, ExportPreset, RenderOptions, TemplateSpec
from .templates import create_sample_design

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_JSON_BYTES = 1024 * 1024
MAX_UPLOAD_BYTES = 40 * 1024 * 1024
MAX_PACK_UPLOAD_BYTES = 120 * 1024 * 1024
MAX_DISCARD_BYTES = 64 * 1024 * 1024
MAX_LAYERS = 10
MAX_BATCH_OUTPUTS = 500
MIN_OUTPUT_EDGE, MAX_OUTPUT_EDGE = 200, 4000
SAMPLE_ID = "sample"
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}
CSP = "default-src 'self'; img-src 'self' blob: data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"

ERROR_TEXTS = {
    "too_many_pixels": "The picture has more than 80 megapixels.",
    "bad_image": "The file is not a readable PNG, JPEG or WebP picture.",
    "name_missing": "The template needs a name.",
    "photo_too_small": "The product photo must be at least 200 × 200 pixels.",
    "mask_empty": "The mask does not cover any part of the product.",
    "bad_pack": "The file is not a template package.",
    "pack_too_large": "The template package is too large.",
    "pack_version": "The template package was made by a different version.",
}


class ApiError(Exception):
    """`code` is translated by the interface; `message` is the English text."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _invalid(message: str) -> ApiError:
    return ApiError(HTTPStatus.BAD_REQUEST, "invalid_request", message)


def _number(payload: dict[str, Any], key: str, default: float, low: float, high: float) -> float:
    value = payload.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not -1e9 < value < 1e9:
        raise _invalid(f"'{key}' must be a number.")  # The range test is also false for NaN
    return min(high, max(low, float(value)))


def _choice(payload: dict[str, Any], key: str, default: str, allowed: tuple[str, ...]) -> Any:
    value = payload.get(key, default)
    if value not in allowed:
        raise _invalid(f"'{key}' must be one of: {', '.join(allowed)}.")
    return value


def _list(payload: dict[str, Any], key: str, limit: int) -> list[Any]:
    value = payload.get(key)
    if not isinstance(value, list) or not 1 <= len(value) <= limit:
        raise _invalid(f"'{key}' must be a list of 1 to {limit} entries.")
    return value


def _placement(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "fit": _choice(payload, "fit", "contain", ("contain", "cover", "stretch")),
        "align_x": _choice(payload, "align_x", "center", ("left", "center", "right")),
        "align_y": _choice(payload, "align_y", "center", ("top", "center", "bottom")),
        "scale": _number(payload, "scale", 0.88, 0.1, 2.5),
        "rotation_deg": _number(payload, "rotation_deg", 0.0, -360.0, 360.0),
        "offset_x": _number(payload, "offset_x", 0.0, -1.0, 1.0),
        "offset_y": _number(payload, "offset_y", 0.0, -1.0, 1.0),
    }


def _color(value: Any) -> str | None:
    if value in (None, "", ORIGINAL_COLOR):
        return None
    if not isinstance(value, str):
        raise _invalid("A color must be written as #RRGGBB.")
    parse_hex_color(value)
    return value


def _render_options(payload: dict[str, Any]) -> RenderOptions:
    return RenderOptions(
        **_placement(payload),
        quad=None if payload.get("quad") is None else parse_quad(payload["quad"]),
        curvature=None if payload.get("curvature") is None else _number(payload, "curvature", 0.0, 0.0, 0.85),
        displacement_strength=_number(payload, "displacement_strength", 8.0, 0.0, 60.0),
        shadow_opacity=_number(payload, "shadow_opacity", 0.55, 0.0, 1.0),
        highlight_opacity=_number(payload, "highlight_opacity", 0.30, 0.0, 1.0),
        design_opacity=_number(payload, "design_opacity", 1.0, 0.0, 1.0),
        product_color=_color(payload.get("product_color")),
    )


def _preset(payload: dict[str, Any], default: str) -> ExportPreset:
    preset_id = payload.get("preset_id", default)
    if preset_id == "custom":
        return ExportPreset(
            id="custom",
            name="Custom",
            platform="Custom",
            width=int(_number(payload, "custom_width", 2000, MIN_OUTPUT_EDGE, MAX_OUTPUT_EDGE)),
            height=int(_number(payload, "custom_height", 2000, MIN_OUTPUT_EDGE, MAX_OUTPUT_EDGE)),
            dpi=int(_number(payload, "dpi", 300, 36, 1200)),
            format=_choice(payload, "format", "PNG", tuple(EXTENSIONS)),
            quality=int(_number(payload, "quality", 92, 1, 100)),
        )
    if not isinstance(preset_id, str) or preset_id not in EXPORT_PRESETS:
        raise _invalid("Unknown export preset.")
    return EXPORT_PRESETS[preset_id]


def _png_data_url(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=1)  # Stays on this computer, so speed matters more than size
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class MockupForgeServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let a second program share the port instead of reporting it as taken.
    allow_reuse_address = os.name != "nt"

    def __init__(self, address: tuple[str, int], data_dir: Path | None = None) -> None:
        super().__init__(address, MockupForgeHandler)
        self.library = TemplateLibrary(data_dir)
        self.assets = AssetStore()
        self.jobs = JobManager()
        self.full_size_gate = threading.Lock()  # One full-size render at a time bounds memory use

    def server_close(self) -> None:
        super().server_close()
        if hasattr(self, "jobs"):  # Missing if the port could not be opened
            self.jobs.close()


class MockupForgeHandler(BaseHTTPRequestHandler):
    server: MockupForgeServer
    server_version = "MockupForge"
    sys_version = ""
    timeout = 60

    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("MOCKUPFORGE_QUIET") != "1":
            super().log_message(format, *args)

    # --- plumbing ------------------------------------------------------------------------------

    def _headers(self, status: int, content_type: str, length: int, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        if filename:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}")
        self.end_headers()

    def _send_bytes(self, status: int, content_type: str, data: bytes, filename: str | None = None) -> None:
        self._headers(status, content_type, len(data), filename)
        self.wfile.write(data)

    def _send_json(self, status: int, data: Any) -> None:
        self._send_bytes(status, CONTENT_TYPES[".json"], json.dumps(data).encode("utf-8"))

    def _check_caller(self) -> None:
        """Any web page can send requests to this computer; only our own page may be answered."""
        host = self.headers.get("Host", "")
        try:
            parts = urlsplit(f"//{host}")
            trusted = parts.hostname in LOOPBACK_HOSTS and (parts.port or 80) == self.server.server_address[1]
        except ValueError:
            trusted = False
        origin = self.headers.get("Origin")
        if not trusted or (origin is not None and origin != f"http://{host}"):
            raise ApiError(HTTPStatus.FORBIDDEN, "forbidden", "Requests from other sites are not accepted.")

    def _read_body(self, limit: int, content_type: str) -> bytes:
        if self.headers.get_content_type() != content_type:
            raise ApiError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "invalid_request", f"Send the data as {content_type}.")
        text = self.headers.get("Content-Length", "")
        if not (text.isascii() and text.isdigit()):
            raise ApiError(HTTPStatus.LENGTH_REQUIRED, "invalid_request", "Content-Length is missing.")
        length = int(text)
        if length > limit:
            message = f"The file is larger than {limit // (1024 * 1024)} MB."
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too_large", message)
        self._body_read = True
        return self.rfile.read(length)

    def _send_error(self, status: int, code: str, message: str) -> None:
        text = self.headers.get("Content-Length", "")
        if not self._body_read and text.isascii() and text.isdigit():
            # Answering while the browser still sends would break the connection, so the rest is dropped first.
            rest = min(int(text), MAX_DISCARD_BYTES)
            while rest > 0 and (chunk := self.rfile.read(min(rest, 1024 * 1024))):
                rest -= len(chunk)
        self._send_json(status, {"error": code, "message": message})

    def _read_json(self) -> dict[str, Any]:
        try:
            payload = json.loads(self._read_body(MAX_JSON_BYTES, "application/json").decode("utf-8"))
        except (ValueError, RecursionError) as exc:
            raise _invalid("The request is not valid JSON.") from exc
        if not isinstance(payload, dict):
            raise _invalid("The request must be a JSON object.")
        return payload

    def _handle(self, method: str) -> None:
        self._body_read = False
        try:
            try:
                self._check_caller()
                self._route(method, unquote(urlsplit(self.path).path))
            except ApiError as exc:
                self._send_error(exc.status, exc.code, exc.message)
            except ValueError as exc:  # Raised by the image code for input it cannot use
                text = str(exc)
                code = text if text in ERROR_TEXTS else "invalid_request"
                self._send_error(HTTPStatus.BAD_REQUEST, code, ERROR_TEXTS.get(text, text))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self._send_error(HTTPStatus.INTERNAL_SERVER_ERROR, "internal", "Internal error.")

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_DELETE(self) -> None:
        self._handle("DELETE")

    # --- routes --------------------------------------------------------------------------------

    def _route(self, method: str, path: str) -> None:
        if not path.startswith("/api/"):
            if method == "GET":
                return self._static(path)
            raise ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found.")
        fixed = {
            ("GET", "/api/meta"): self._meta,
            ("POST", "/api/assets"): self._upload,
            ("POST", "/api/render"): self._render,
            ("POST", "/api/export"): self._export,
            ("POST", "/api/batch"): self._batch_start,
            ("POST", "/api/templates"): self._template_create,
            ("POST", "/api/templates/import"): self._template_import,
        }
        if (method, path) in fixed:
            return fixed[method, path]()
        patterns = (
            ("GET", r"/api/templates/([\w-]+)/thumb", self._template_thumb),
            ("GET", r"/api/templates/([\w-]+)/export", self._template_export),
            ("DELETE", r"/api/templates/([\w-]+)", self._template_delete),
            ("GET", r"/api/batch/([0-9a-f]+)", self._batch_state),
            ("POST", r"/api/batch/([0-9a-f]+)/cancel", self._batch_cancel),
            ("GET", r"/api/batch/([0-9a-f]+)/download", self._batch_download),
        )
        for verb, pattern, action in patterns:
            match = re.fullmatch(pattern, path)
            if verb == method and match:
                try:
                    return action(match.group(1))
                except KeyError as exc:
                    raise ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found.") from exc
        raise ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found.")

    def _static(self, path: str) -> None:
        rel = "index.html" if path == "/" else path.lstrip("/")
        try:
            candidate = (WEB_DIR / rel).resolve()
            found = candidate.is_relative_to(WEB_DIR) and candidate.is_file()
        except (OSError, ValueError):  # For example a null character in the name
            found = False
        if not found or candidate.suffix not in CONTENT_TYPES:
            raise ApiError(HTTPStatus.NOT_FOUND, "not_found", "Not found.")
        self._send_bytes(HTTPStatus.OK, CONTENT_TYPES[candidate.suffix], candidate.read_bytes())

    def _meta(self) -> None:
        self._send_json(
            HTTPStatus.OK,
            {
                "version": __version__,
                "templates": [spec_to_json(t) for t in self.server.library.specs()],
                "presets": [vars(p) for p in EXPORT_PRESETS.values()],
                "swatches": COLOR_SWATCHES,
                "limits": {
                    "layers": MAX_LAYERS,
                    "outputs": MAX_BATCH_OUTPUTS,
                    "uploadBytes": MAX_UPLOAD_BYTES,
                    "packBytes": MAX_PACK_UPLOAD_BYTES,
                },
            },
        )

    def _upload(self) -> None:
        asset_id, img = self.server.assets.add(self._read_body(MAX_UPLOAD_BYTES, "application/octet-stream"))
        self._send_json(HTTPStatus.CREATED, {"id": asset_id, "width": img.width, "height": img.height})

    def _asset(self, asset_id: Any) -> Image.Image:
        if asset_id in (None, SAMPLE_ID):
            return create_sample_design(2000)
        try:
            return self.server.assets.get(str(asset_id))
        except KeyError as exc:
            # The page answers this by uploading the file again.
            raise ApiError(HTTPStatus.GONE, "asset_missing", "The picture has to be uploaded again.") from exc

    def _layers(self, payload: dict[str, Any]) -> Image.Image | list[ArtLayer]:
        raw = payload.get("layers")
        if raw is None:
            return self._asset(payload.get("asset_id"))
        if not isinstance(raw, list) or len(raw) > MAX_LAYERS or not all(isinstance(x, dict) for x in raw):
            raise _invalid(f"'layers' must be a list of at most {MAX_LAYERS} layers.")
        return [
            ArtLayer(self._asset(x.get("asset_id")), **_placement(x), opacity=_number(x, "opacity", 1.0, 0.0, 1.0))
            for x in raw
            if x.get("visible", True)
        ]

    def _spec(self, payload: dict[str, Any]) -> TemplateSpec:
        try:
            return self.server.library.spec(str(payload.get("template_id", "tshirt")))
        except KeyError as exc:
            raise ApiError(HTTPStatus.NOT_FOUND, "template_missing", "This template does not exist.") from exc

    def _render(self) -> None:
        payload = self._read_json()
        spec = self._spec(payload)
        opts = _render_options(payload)
        size = int(_number(payload, "canvas_size", 800, 200, 1000))
        assets = self.server.library.assets(spec.id, size)
        rendered = composite_mockup(assets, self._layers(payload), opts)
        before = composite_mockup(assets, None, opts)
        self._send_json(
            HTTPStatus.OK,
            {
                "image_b64": _png_data_url(rendered),
                "before_b64": _png_data_url(before),
                "width": rendered.width,
                "height": rendered.height,
            },
        )

    def _export(self) -> None:
        payload = self._read_json()
        spec = self._spec(payload)
        preset = _preset(payload, "etsy_square")
        framing = resolve_framing(str(payload.get("framing", "auto")), spec)
        opts = _render_options(payload)
        layers = self._layers(payload)
        with self.server.full_size_gate:
            assets = self.server.library.assets(spec.id, render_size_for(preset, spec, framing))
            encoded = export_image_bytes(composite_mockup(assets, layers, opts), preset, framing)
        name = f"mockupforge-{spec.id}-{preset.width}x{preset.height}.{EXTENSIONS[preset.format]}"
        self._send_bytes(HTTPStatus.OK, f"image/{preset.format.lower()}", encoded, filename=name)

    def _batch_start(self) -> None:
        payload = self._read_json()
        designs = []
        for item in _list(payload, "designs", 200) if payload.get("designs") else [{"name": "sample-emblem"}]:
            if not isinstance(item, dict):
                raise _invalid("Each design needs a name and a picture.")
            asset_id = item.get("asset_id")
            self._asset(asset_id)  # Report a missing upload now, not in the middle of the job
            designs.append((str(item.get("name") or "design"), lambda a=asset_id: self._asset(a)))
        template_ids = [str(t) for t in _list(payload, "template_ids", 100)]
        colors = [_color(c) or ORIGINAL_COLOR for c in _list(payload, "colors", 50)]
        preset = _preset(payload, "web_preview")
        framing = _choice(payload, "framing", "auto", ("auto", "crop", "extend"))
        opts = _render_options(payload)
        library, gate = self.server.library, self.server.full_size_gate
        total = len(plan_batch(designs, template_ids, colors, library))
        if total > MAX_BATCH_OUTPUTS:
            message = f"A batch can have at most {MAX_BATCH_OUTPUTS} outputs."
            raise ApiError(HTTPStatus.BAD_REQUEST, "too_many_outputs", message)

        def work(target: Any, on_item: Any, should_stop: Any) -> Any:
            return run_batch_matrix(
                designs,
                template_ids,
                colors,
                opts,
                preset,
                zip_target=target,
                framing=framing,
                library=library,
                on_item=on_item,
                should_stop=should_stop,
                gate=gate,
            )[0]

        try:
            state = self.server.jobs.start(total, work)
        except RuntimeError as exc:
            raise ApiError(HTTPStatus.CONFLICT, "busy", "Another batch is still running.") from exc
        self._send_json(HTTPStatus.ACCEPTED, state)

    def _batch_state(self, job_id: str) -> None:
        self._send_json(HTTPStatus.OK, self.server.jobs.state(job_id))

    def _batch_cancel(self, job_id: str) -> None:
        self._read_json()  # Unread data would make Windows reset the connection before the answer arrives
        self._send_json(HTTPStatus.OK, self.server.jobs.cancel(job_id))

    def _batch_download(self, job_id: str) -> None:
        self.server.jobs.copy_result(
            job_id,
            lambda size: self._headers(HTTPStatus.OK, "application/zip", size, "mockupforge-batch.zip"),
            self.wfile.write,
        )

    def _template_thumb(self, template_id: str) -> None:
        buf = io.BytesIO()
        self.server.library.assets(template_id, 360).base_rgb.save(buf, format="PNG")
        self._send_bytes(HTTPStatus.OK, "image/png", buf.getvalue())

    def _template_create(self) -> None:
        payload = self._read_json()
        if not payload.get("photo_id"):
            raise _invalid("A product photo is needed.")
        spec = self.server.library.create(
            payload,
            self._asset(payload["photo_id"]),
            mask=self._asset(payload["mask_id"]) if payload.get("mask_id") else None,
            invert_mask=payload.get("mask_invert") is True,
            mask_polygon=payload.get("mask_polygon"),
            displacement=self._asset(payload["displacement_id"]) if payload.get("displacement_id") else None,
        )
        self._send_json(HTTPStatus.CREATED, spec_to_json(spec))

    def _template_import(self) -> None:
        data = self._read_body(MAX_PACK_UPLOAD_BYTES, "application/octet-stream")
        self._send_json(HTTPStatus.CREATED, spec_to_json(self.server.library.import_pack(data)))

    def _template_export(self, template_id: str) -> None:
        pack = self.server.library.export_pack(template_id)
        name = re.sub(r"[^\w-]+", "-", self.server.library.spec(template_id).name_en).strip("-") or "template"
        self._send_bytes(HTTPStatus.OK, "application/octet-stream", pack, filename=f"{name}.mfpack")

    def _template_delete(self, template_id: str) -> None:
        self.server.library.delete(template_id)
        self._send_json(HTTPStatus.OK, {"deleted": template_id})


def create_server(host: str = "127.0.0.1", port: int = 47850, data_dir: Path | None = None) -> MockupForgeServer:
    if host not in LOOPBACK_HOSTS:
        raise ValueError("MockupForge has no login, so it only listens on this computer (127.0.0.1).")
    return MockupForgeServer((host, port), data_dir)


def main() -> None:
    parser = argparse.ArgumentParser(prog="mockupforge", description="Offline product mockup studio")
    parser.add_argument("--port", type=int, default=int(os.environ.get("MOCKUPFORGE_PORT", "47850")))
    parser.add_argument("--open", action="store_true", help="open the studio in the default browser")
    args = parser.parse_args()
    try:
        server = create_server(port=args.port)
    except OSError as exc:
        raise SystemExit(f"Port {args.port} cannot be used ({exc.strerror}). Try: --port {args.port + 1}") from exc
    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"MockupForge Studio running at {url} (stop with Ctrl+C)", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
