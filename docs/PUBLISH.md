# MockupForge — Publish & Portfolio Metadata

- **Repository:** [mockup-forge](https://github.com/zaferaltun05/mockup-forge)
- **Short Description (EN):** Offline product mockup studio in Python (Pillow + NumPy) with perspective, folds and light, templates from own photos, and Etsy/Shopify batch export.
- **Short Description (TR):** Perspektif, kıvrım ve ışığa uyan, kendi fotoğrafından şablon yapan, Etsy/Shopify için toplu çıktı alan çevrimdışı Python ürün mockup stüdyosu.
- **GitHub Topics:** `mockup-generator`, `pillow`, `numpy`, `python`, `image-processing`, `perspective-transform`, `ecommerce`, `etsy`, `shopify`, `local-first`
- **Technologies:** Python 3.11+, Pillow, NumPy, HTML5 Canvas, Vanilla ES Modules, pytest, GitHub Actions

## Highlights
- Five drawn templates, and templates from the user's own product photos: folds and light are measured in the photo.
- Perspective from four corners, cylinder curve, displacement and recoloring in NumPy and Pillow, on premultiplied color and with bounded memory.
- Artwork layers, before/after slider, batch matrix with progress and cancel, Etsy and Shopify sizes, own size and DPI.
- Portable `.mfpack` template format with strict import checks.
- Local server that refuses other web pages; tests for pixels, templates, batches and HTTP, plus a browser check in Edge.

## Portfolio Summary (EN)
MockupForge is an offline mockup studio in Python. It fits artwork to product pictures with perspective, curve, folds and light, turns own product photos into reusable templates and renders whole product series for Etsy and Shopify.

## Resume / Job Application Bullet
- Built MockupForge (Python, NumPy, Pillow, HTML5 Canvas), an offline mockup studio with perspective and fold-aware artwork placement, templates generated from product photos and cancellable batch rendering, covered by pixel, HTTP and browser tests.

## Making a release

1. `python -m pytest`, `python scripts/package.py`, `python scripts/smoke_package.py`
2. Push to `main` and wait until the GitHub Actions run is green.
3. Create the tag and the release, and attach the ZIP and `SHA256SUMS.txt` from `releases/v<version>/`.
