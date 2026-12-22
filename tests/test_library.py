import hashlib
import io
import json
import zipfile

import numpy as np
from PIL import Image, ImageDraw
import pytest

from mockupforge.engine import composite_mockup, render_size_for
from mockupforge.library import TemplateLibrary
from mockupforge.models import EXPORT_PRESETS, RenderOptions

QUAD = [[0.3, 0.3], [0.7, 0.3], [0.7, 0.7], [0.3, 0.7]]
FLAT = RenderOptions(displacement_strength=0, shadow_opacity=0, highlight_opacity=0, canvas_size=600)


def product_photo(size=(600, 400)):
    """A gray product with a dark vertical fold at x = 50 % on a green background."""
    img = Image.new("RGB", size, (40, 160, 60))
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.rectangle((0.2 * w, 0.1 * h, 0.8 * w, 0.9 * h), fill=(200, 200, 200))
    draw.rectangle((0.48 * w, 0.1 * h, 0.52 * w, 0.9 * h), fill=(110, 110, 110))
    return img


def product_mask(size=(600, 400)):
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rectangle((0.2 * size[0], 0.1 * size[1], 0.8 * size[0], 0.9 * size[1]), fill=255)
    return mask


@pytest.fixture
def library(tmp_path):
    return TemplateLibrary(tmp_path / "data")


def test_template_from_photo_survives_a_restart_and_keeps_the_photo_unchanged(library, tmp_path):
    source = tmp_path / "photo.png"
    product_photo().save(source)
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    spec = library.create({"name": "Tişört önü", "quad": QUAD}, Image.open(source), mask=product_mask())
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before

    again = TemplateLibrary(tmp_path / "data").specs()[-1]
    assert (again.id, again.name_tr, again.kind, again.aspect) == (spec.id, "Tişört önü", "user", 1.5)


def test_photo_template_reads_light_from_the_photo_and_stays_inside_the_mask(library):
    wide = [[0.05, 0.3], [0.95, 0.3], [0.95, 0.7], [0.05, 0.7]]
    spec = library.create({"name": "x", "quad": wide}, product_photo(), mask=product_mask())
    assets = library.assets(spec.id, 600)
    assert assets.shadow_map[200, 300] < 0.7 < 0.95 < assets.shadow_map[200, 200]
    assert np.ptp(assets.displacement[200, 250:350].astype(float)) > 0.1

    red = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
    options = RenderOptions(fit="stretch", scale=1.0, shadow_opacity=1.0, highlight_opacity=0, canvas_size=600)
    out = np.asarray(composite_mockup(assets, red, options)).astype(int)
    assert out[200, 200, 0] > 230 and out[200, 200, 1] < 20  # On the product
    assert out[200, 300, 0] < 180  # The fold darkens the artwork
    assert tuple(out[200, 60]) == (40, 160, 60)  # Artwork does not spill over the edge


def test_recoloring_a_photo_changes_only_the_product(library):
    spec = library.create({"name": "x", "quad": QUAD}, product_photo(), mask=product_mask())
    blue = RenderOptions(product_color="#1F3552", canvas_size=600)
    out = np.asarray(composite_mockup(library.assets(spec.id, 600), None, blue)).astype(int)
    assert abs(out[200, 200] - (0x1F, 0x35, 0x52)).max() <= 3
    assert tuple(out[10, 10]) == (40, 160, 60)

    plain = library.create({"name": "x", "quad": QUAD}, product_photo())
    assert not plain.supports_recolor


def test_mask_from_outline_alpha_and_inverted_picture(library):
    outline = [[0.2, 0.1], [0.8, 0.1], [0.8, 0.9], [0.2, 0.9]]
    alpha = Image.new("RGBA", (600, 400), (255, 255, 255, 0))
    alpha.putalpha(product_mask())
    inverted = product_mask().point(lambda v: 255 - v)
    variants = [{"mask_polygon": outline}, {"mask": alpha}, {"mask": inverted, "invert_mask": True}]
    for options in variants:
        spec = library.create({"name": "x", "quad": QUAD}, product_photo(), **options)
        mask = np.asarray(library.assets(spec.id, 600).product_mask)
        assert mask[200, 300] == 255 and mask[200, 60] == 0

    with pytest.raises(ValueError, match="mask_empty"):
        library.create({"name": "x", "quad": QUAD}, product_photo(), mask=Image.new("L", (10, 10), 0))


def test_own_displacement_map_is_used(library):
    white = Image.new("L", (600, 400), 255)
    spec = library.create({"name": "x", "quad": QUAD}, product_photo(), displacement=white)
    assert library.assets(spec.id, 600).displacement.min() == 1.0


def test_pack_round_trip_gives_the_same_picture(library, tmp_path):
    spec = library.create({"name": "Kupa / 1", "quad": QUAD, "curvature": 0.2}, product_photo(), mask=product_mask())
    other = TemplateLibrary(tmp_path / "other computer")
    copy = other.import_pack(library.export_pack(spec.id))
    assert (copy.name_en, copy.default_curvature) == ("Kupa / 1", 0.2) and copy.id != spec.id
    art = Image.new("RGBA", (80, 80), (200, 20, 90, 255))
    first = composite_mockup(library.assets(spec.id, 600), art, FLAT)
    second = composite_mockup(other.assets(copy.id, 600), art, FLAT)
    assert np.array_equal(np.asarray(first), np.asarray(second))


def _pack(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files:
            zf.writestr(name, data)
    return buf.getvalue()


def test_bad_packs_are_refused_and_leave_nothing_behind(library, tmp_path):
    photo = io.BytesIO()
    product_photo().save(photo, "PNG")
    good = {"format": "mockupforge-template", "version": 1, "name": "x", "quad": QUAD}
    manifest = ("manifest.json", json.dumps(good))
    base = ("base.png", photo.getvalue())
    cases = {
        "path outside": _pack([manifest, base, ("../../evil.txt", b"x")]),
        "missing photo": _pack([manifest]),
        "no zip": b"hello",
        "photo is no picture": _pack([manifest, ("base.png", b"hello")]),
        "broken description": _pack([("manifest.json", b"{"), base]),
        "description is a list": _pack([("manifest.json", b"[]"), base]),
        "newer version": _pack([("manifest.json", json.dumps({**good, "version": 2})), base]),
        "crossed corners": _pack([("manifest.json", json.dumps({**good, "quad": QUAD[::-1]})), base]),
        "too large": _pack([manifest, base, ("mask.png", bytes(201 * 1024 * 1024))]),
    }
    for data in cases.values():
        with pytest.raises(ValueError):
            library.import_pack(data)
    assert not library.root.exists() or list(library.root.iterdir()) == []
    assert not list(tmp_path.rglob("evil.txt"))


def test_delete_and_unknown_or_unsafe_ids(library):
    spec = library.create({"name": "x", "quad": QUAD}, product_photo())
    library.assets(spec.id, 300)
    library.delete(spec.id)
    for template_id in (spec.id, "..", "tshirt", "user-../../x"):
        with pytest.raises(KeyError):
            library.delete(template_id)
    with pytest.raises(KeyError):
        library.assets(spec.id, 300)


def test_a_damaged_template_does_not_hide_the_others(library):
    broken = library.create({"name": "broken", "quad": QUAD}, product_photo())
    library.create({"name": "fine", "quad": QUAD}, product_photo())
    (library.root / broken.id / "manifest.json").write_text("{", encoding="utf-8")
    assert [s.name_en for s in library.specs() if s.kind == "user"] == ["fine"]


def test_photo_is_not_rendered_larger_than_it_is(library):
    spec = library.create({"name": "x", "quad": QUAD}, product_photo())
    size = render_size_for(EXPORT_PRESETS["studio_square"], spec, "crop")
    assert size == 600 and library.assets(spec.id, size).base_rgb.size == (600, 400)
