import http.client
import io
import json
import re
import time
import zipfile

import numpy as np
from PIL import Image
import pytest

from mockupforge.jobs import AssetStore
from mockupforge.server import WEB_DIR, create_server


def picture(size=(300, 200), color=(220, 30, 30, 255), fmt="PNG", **options):
    buf = io.BytesIO()
    img = Image.new("RGBA", size, color)
    (img.convert("RGB") if fmt == "JPEG" else img).save(buf, fmt, **options)
    return buf.getvalue()


def wait_for(client, job):
    deadline = time.time() + 60
    while job["status"] in ("queued", "running"):
        assert time.time() < deadline
        time.sleep(0.05)
        job = client.json("GET", f"/api/batch/{job['id']}")[1]
    return job


def test_every_text_exists_in_both_languages():
    en, tr = (json.loads((WEB_DIR / "locales" / f"{x}.json").read_text(encoding="utf-8")) for x in ("en", "tr"))
    assert sorted(en) == sorted(tr)
    assert all(text.strip() for text in (*en.values(), *tr.values()))
    for key in en:
        assert set(re.findall(r"\{\w+\}", en[key])) == set(re.findall(r"\{\w+\}", tr[key])), key

    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    code = "".join((WEB_DIR / f).read_text(encoding="utf-8") for f in ("app.js", "common.js", "creator.js"))
    used = set(re.findall(r'data-i18n(?:-label)?="([^"]+)"', html))
    used |= set(re.findall(r'"((?:app|layers|studio|batch|creator|preset|error|theme)\.\w+)"', code))
    assert used <= set(en), used - set(en)
    server = (WEB_DIR.parent / "server.py").read_text(encoding="utf-8")
    codes = set(re.findall(r'HTTPStatus\.\w+, "(\w+)"', server)) | set(re.findall(r'^    "(\w+)": "', server, re.M))
    assert codes and {f"error.{c}" for c in codes} <= set(en)


def test_every_element_used_by_the_code_exists():
    ids = set(re.findall(r'\bid="([^"]+)"', (WEB_DIR / "index.html").read_text(encoding="utf-8")))
    for name in ("app.js", "common.js", "creator.js"):
        code = (WEB_DIR / name).read_text(encoding="utf-8")
        assert set(re.findall(r'\$\("([^"]+)"\)', code)) <= ids


def test_meta_thumbnail_and_preview(client):
    meta = client.json("GET", "/api/meta")[1]
    assert len(meta["templates"]) == 5 and len(meta["presets"]) == 6
    status, thumb = client.request("GET", "/api/templates/mug/thumb")
    assert status == 200 and Image.open(io.BytesIO(thumb)).size == (360, 360)
    status, res = client.json("POST", "/api/render", {"template_id": "poster", "canvas_size": 500})
    assert status == 200 and (res["width"], res["height"]) == (500, 500)
    assert res["image_b64"] != res["before_b64"]


def test_uploaded_layers_and_custom_export(client):
    asset = client.json("POST", "/api/assets", picture())[1]
    assert (asset["width"], asset["height"]) == (300, 200)
    body = {
        "template_id": "poster",
        "layers": [{"asset_id": "sample"}, {"asset_id": asset["id"], "fit": "stretch", "scale": 1}],
        "preset_id": "custom",
        "custom_width": 640,
        "custom_height": 400,
        "dpi": 150,
        "format": "JPEG",
        "quality": 90,
    }
    status, data = client.request("POST", "/api/export", body)
    img = Image.open(io.BytesIO(data))
    assert (status, img.format, img.size, img.info["dpi"]) == (200, "JPEG", (640, 400), (150, 150))
    red, green, _ = np.asarray(img)[200, 320]
    assert red > 180 and green < 90


def test_batch_job_download_and_unknown_template(client):
    asset = client.json("POST", "/api/assets", picture())[1]["id"]
    body = {
        "designs": [{"name": "logo", "asset_id": asset}, {"name": "logo", "asset_id": asset}],
        "template_ids": ["tshirt", "nope"],
        "colors": ["original"],
    }
    status, job = client.json("POST", "/api/batch", body)
    assert status == 202 and job["total"] == 4
    job = wait_for(client, job)
    assert (job["status"], job["completed"], job["failed"], len(job["errors"])) == ("done", 2, 2, 2)
    status, data = client.request("GET", f"/api/batch/{job['id']}/download")
    assert zipfile.ZipFile(io.BytesIO(data)).namelist() == ["logo_tshirt_original.png", "logo_tshirt_original_001.png"]

    job = wait_for(client, client.json("POST", "/api/batch", {**body, "template_ids": ["nope"]})[1])
    assert job["status"] == "failed"
    assert client.request("GET", f"/api/batch/{job['id']}/download")[0] == 404


def test_batch_cancel_and_one_at_a_time(client):
    body = {"template_ids": ["tshirt", "mug", "tote"], "colors": ["original", "#1F3552"], "preset_id": "etsy_square"}
    job = client.json("POST", "/api/batch", body)[1]
    assert client.json("POST", "/api/batch", body)[0] == 409
    assert client.json("POST", f"/api/batch/{job['id']}/cancel", {})[0] == 200
    assert wait_for(client, job)["status"] == "cancelled"


def test_template_create_export_import_delete(client):
    photo = client.json("POST", "/api/assets", picture((400, 300), (230, 230, 230, 255)))[1]["id"]
    quad = [[0.3, 0.3], [0.7, 0.3], [0.7, 0.7], [0.3, 0.7]]
    outline = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    status, spec = client.json(
        "POST", "/api/templates", {"name": "Kutu", "photo_id": photo, "quad": quad, "mask_polygon": outline}
    )
    assert status == 201 and spec["supports_recolor"]
    status, pack = client.request("GET", f"/api/templates/{spec['id']}/export")
    assert status == 200
    assert client.json("DELETE", f"/api/templates/{spec['id']}")[0] == 200
    status, copy = client.json("POST", "/api/templates/import", pack)
    assert status == 201 and copy["name_tr"] == "Kutu"
    res = client.json("POST", "/api/render", {"template_id": copy["id"], "product_color": "#1F3552"})[1]
    assert (res["width"], res["height"]) == (400, 300)
    assert client.json("DELETE", "/api/templates/tshirt")[0] == 404
    status, error = client.json("POST", "/api/templates", {"name": " ", "photo_id": photo, "quad": quad})
    assert (status, error["error"]) == (400, "name_missing")


@pytest.mark.parametrize(
    "headers",
    [{"Host": "evil.example"}, {"Host": "127.0.0.1:1"}, {"Origin": "http://evil.example"}, {"Origin": "null"}],
)
def test_requests_from_other_sites_are_refused(client, headers):
    assert client.request("POST", "/api/render", {}, headers)[0] == 403
    if "Host" in headers:  # DNS rebinding could otherwise read answers
        assert client.request("GET", "/api/meta", headers=headers)[0] == 403


def test_own_page_is_accepted_and_plain_text_is_not(client):
    assert client.request("POST", "/api/render", {}, {"Origin": client.base})[0] == 200
    assert client.request("POST", "/api/render", {}, {"Content-Type": "text/plain"})[0] == 415


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"layers": "x"},
        {"layers": [{}] * 11},
        {"scale": "big"},
        {"scale": float("nan")},
        {"quad": [[0, 0], [0.1, 0.1], [0.2, 0.2], [0.3, 0.3]]},
        {"quad": [1, 2, 3, 4]},
        {"product_color": "zzz"},
        {"product_color": 5},
        {"fit": "xx"},
        {"fit": []},
    ],
)
def test_bad_values_are_client_errors(client, body):
    status, error = client.json("POST", "/api/render", body)
    assert (status, error["error"]) == (400, "invalid_request")


def test_other_bad_requests(client):
    assert client.request("POST", "/api/render", b"{", {"Content-Type": "application/json"})[0] == 400
    assert client.json("POST", "/api/render", {"template_id": "nope"})[0] == 404
    assert client.json("POST", "/api/render", {"layers": [{"asset_id": "gone"}]})[1]["error"] == "asset_missing"
    assert client.json("POST", "/api/export", {"preset_id": "nope"})[0] == 400
    assert client.json("POST", "/api/batch", {"template_ids": [], "colors": ["original"]})[0] == 400
    for path in ("/../server.py", "/%2e%2e/server.py", "/..%5cserver.py", "/a%00b", "/C:/Windows/win.ini", "/api/x"):
        assert client.request("GET", path)[0] == 404, path


def test_unusable_uploads_are_refused(client):
    huge = io.BytesIO()
    Image.new("1", (13000, 13000)).save(huge, "PNG")  # 20 KB that would unpack to 169 megapixels
    assert client.json("POST", "/api/assets", huge.getvalue())[1]["error"] == "too_many_pixels"
    for data in (b"", b"hello", picture()[:200], b"<svg xmlns='http://www.w3.org/2000/svg'/>"):
        assert client.json("POST", "/api/assets", data)[1]["error"] == "bad_image"

    conn = http.client.HTTPConnection("127.0.0.1", client.server.server_address[1], timeout=10)
    conn.putrequest("POST", "/api/assets")
    conn.putheader("Content-Type", "application/octet-stream")
    conn.putheader("Content-Length", "-1")
    conn.endheaders()
    assert conn.getresponse().status == 411
    conn.close()


def test_too_large_upload_gets_an_answer(client):
    status, error = client.json("POST", "/api/assets", bytes(41 * 1024 * 1024))
    assert (status, error["error"]) == (413, "too_large")


def test_phone_photos_are_turned_upright(client):
    exif = Image.Exif()
    exif[0x0112] = 6  # Turned by 90 degrees
    asset = client.json("POST", "/api/assets", picture((300, 200), fmt="JPEG", exif=exif))[1]
    assert (asset["width"], asset["height"]) == (200, 300)


def test_upload_store_drops_the_oldest_first():
    first, second = picture(), picture(color=(0, 0, 255, 255))
    store = AssetStore(max_bytes=len(first) + len(second) - 1)
    old, _ = store.add(first)
    new, _ = store.add(second)
    assert store.get(new).size == (300, 200)
    with pytest.raises(KeyError):
        store.get(old)


def test_server_only_listens_on_this_computer():
    with pytest.raises(ValueError):
        create_server("0.0.0.0", 0)
