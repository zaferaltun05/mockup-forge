# MockupForge

<p align="center">
  <img src="mockupforge/web/logo.svg" alt="MockupForge logo" width="120" height="120" />
</p>

MockupForge places your artwork on product pictures: t-shirts, mugs, bags, posters, pillows, or **your own product photo**. It follows perspective, curves, folds and light, and renders whole series for Etsy and Shopify in one go. It runs on your computer with Python (Pillow, NumPy) and is used in the browser. Nothing is uploaded anywhere.

[Türkçe](README.tr.md) · [User guide](docs/USER_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Known limitations](docs/KNOWN_LIMITATIONS.md) · [Security](SECURITY.md)

![Studio with the t-shirt template](docs/screenshots/studio-light-en.png)

## Features

- **Five drawn product templates**: t-shirt, mug, tote bag, framed poster, pillow.
- **Templates from your own photos**: mark the surface, add a mask (draw an outline or use a picture), and the folds and light are read from the photo. Templates can be shared as `.mfpack` files.
- **Surface fitting**: four draggable corners (mouse, touch, keyboard), cylinder curve, displacement along folds.
- **Artwork layers**: up to ten, with order, visibility, opacity, fit, alignment, scale, rotation and shift. PNG transparency is kept.
- **Product color and light**: recoloring that keeps folds and shadows, separate shadow and highlight on the artwork, before/after slider.
- **Batch matrix**: designs × templates × colors into one ZIP, with progress, cancel and an error list.
- **Output**: presets for Etsy and Shopify, or your own size (200–4000 px), DPI and quality, as PNG, JPEG or WebP. If the proportions differ, the background is extended or the picture is cropped.
- **English and Turkish**, light and dark theme.

| Own template from a photo | Batch matrix (Turkish, dark) |
|---|---|
| ![Making a template](docs/screenshots/my-templates-light-en.png) | ![Batch matrix](docs/screenshots/batch-dark-tr.png) |

| Mug (Turkish, dark) | Poster in perspective |
|---|---|
| ![Mug](docs/screenshots/studio-dark-tr.png) | ![Poster](docs/screenshots/studio-poster-perspective.png) |

## Start

**Download:** the portable ZIP and its `SHA256SUMS.txt` are on the [releases page](https://github.com/zaferaltun05/mockup-forge/releases/latest).

You need [Python](https://www.python.org/downloads/) 3.11 or newer.

**Windows:** unpack the ZIP and open `start-mockupforge.cmd`. If Pillow or NumPy is missing, it asks before downloading them once from pypi.org.

**Any system:**

```bash
pip install -r requirements.txt
python -m mockupforge.server --open
```

The studio opens at `http://127.0.0.1:47850`. Use `--port` if that port is taken.

## Development

```bash
pip install -r requirements.txt pytest
python -m pytest                  # pixel, template, batch and HTTP tests
python scripts/package.py         # releases/v1.0.0/*.zip and SHA256SUMS.txt
python scripts/smoke_package.py   # starts that ZIP from an empty folder
```

`scripts/ui-check.mjs` drives the interface in Microsoft Edge; its first lines say how to run it.

## How it was made

MockupForge was developed with AI coding agents (Claude Code and Antigravity) under human direction. The review notes are in [docs/REVIEW.md](docs/REVIEW.md).

## License

MIT, see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
