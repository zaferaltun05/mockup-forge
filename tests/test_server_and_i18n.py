import io
import json
from pathlib import Path
import threading
import urllib.request
import zipfile
from PIL import Image

from mockupforge.server import WEB_DIR, create_server


def test_en_tr_locale_key_parity():
    en = json.loads((WEB_DIR / "locales" / "en.json").read_text(encoding="utf-8"))
    tr = json.loads((WEB_DIR / "locales" / "tr.json").read_text(encoding="utf-8"))
    assert sorted(en.keys()) == sorted(tr.keys())
    for k in en:
        assert en[k].strip()
        assert tr[k].strip()


def test_http_server_meta_render_export_and_batch():
    server = create_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        # 1. GET /api/meta
        with opener.open(f"{base}/api/meta") as r:
            meta = json.loads(r.read().decode("utf-8"))
        assert len(meta["templates"]) == 5
        assert len(meta["presets"]) >= 5

        # 2. GET /api/template/mug/thumb
        with opener.open(f"{base}/api/template/mug/thumb") as r:
            thumb = Image.open(io.BytesIO(r.read()))
        assert thumb.size == (360, 360)

        # 3. POST /api/render
        req = urllib.request.Request(
            f"{base}/api/render",
            data=json.dumps({"template_id": "poster", "canvas_size": 500}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req) as r:
            res = json.loads(r.read().decode("utf-8"))
        assert res["image_b64"].startswith("data:image/png;base64,")
        assert res["before_b64"].startswith("data:image/png;base64,")
        assert res["width"] == 500

        # 4. POST /api/batch -> ZIP with 2 images
        batch_req = urllib.request.Request(
            f"{base}/api/batch",
            data=json.dumps(
                {
                    "template_ids": ["tshirt", "tote"],
                    "colors": ["#F3F1EC"],
                    "preset_id": "web_preview",
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(batch_req) as r:
            zbytes = r.read()
        with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
            assert len(zf.namelist()) == 2
    finally:
        server.shutdown()
        server.server_close()
