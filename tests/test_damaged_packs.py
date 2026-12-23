import io
import json
import zipfile

import pytest

from mockupforge.library import TemplateLibrary


def pack(manifest: str, compression: int) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        zf.writestr("manifest.json", manifest)
        zf.writestr("base.png", bytes(range(256)) * 20)
    return buf.getvalue()


@pytest.mark.parametrize("compression", [zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_a_flipped_byte_is_reported_and_leaves_nothing_behind(tmp_path, compression):
    library = TemplateLibrary(tmp_path)
    data = pack(json.dumps({"format": "mockupforge-template", "version": 1}), compression)
    for position in range(0, len(data), 5):
        broken = bytearray(data)
        broken[position] ^= 0xFF
        with pytest.raises(ValueError):  # The server answers a ValueError with 400 and a text for the user
            library.import_pack(bytes(broken))
    assert not library.root.exists() or not list(library.root.iterdir())


def test_a_manifest_that_is_nested_too_deeply_is_reported(tmp_path):
    with pytest.raises(ValueError, match="bad_pack"):
        TemplateLibrary(tmp_path).import_pack(pack("[" * 1_000_000, zipfile.ZIP_DEFLATED))
