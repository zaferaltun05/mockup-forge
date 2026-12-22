# MockupForge

<p align="center">
  <img src="assets/logo.svg" alt="MockupForge Logo" width="120" height="120" />
</p>

**MockupForge** is a 100% offline, non-destructive product mockup studio built with Python (**Pillow** + **NumPy**) and a lightweight **Atelier Photostudio** web UI. Upload transparent PNG designs, warp them onto custom-drawn product templates (T-Shirt, Ceramic Mug, Canvas Tote Bag, Angled Framed Poster, Throw Pillow) with 4-corner perspective homography, cylindrical curvature, fabric fold displacement, luminance-preserving product color recoloring, and batch high-resolution export for Etsy and Shopify.

- **Turkish documentation:** [README.tr.md](README.tr.md)
- **User Guide:** [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- **Architecture:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Security Policy:** [SECURITY.md](SECURITY.md)

## Features

- **5 Custom-Drawn Studio Product Templates:** Classic Cotton T-Shirt, Ceramic Coffee Mug, Canvas Tote Bag, Angled Framed Poster, and Square Throw Pillow—each generated procedurally with studio lighting, masks, displacement maps, and shading layers.
- **4-Corner Perspective Homography & Interactive Handles:** Exact 8-parameter linear homography (`numpy.linalg.solve` + bicubic warp) with draggable brass-gold corner handles on canvas.
- **Cylindrical Surface Warp & Fabric Fold Displacement:** Horizontal cylindrical projection for mugs/drinkware plus bilinear NumPy displacement map remapping and Multiply/Screen shadow & highlight compositing.
- **Alignment, Scale, Rotation & PNG Transparency:** Full RGBA alpha preservation, `contain` / `cover` / `stretch` fit modes, 9-point alignment, scale, and rotation.
- **Luminance-Preserving Product Recoloring:** Tint masked product bodies (8 built-in swatches) while keeping studio shadows, highlights, fabric folds, and backdrop pixels untouched.
- **Before / After Split-Screen Curtain:** Real-time interactive slider comparing the blank product vs. final composited mockup.
- **Batch Matrix & High-Res Export Presets:** Combine `N designs × M templates × K colors` into a single downloadable ZIP archive or output folder with Etsy (`2700×2025`, `2000×2000`), Shopify (`2048×2048`, `1600×2000`), and 4K (`3000×3000`) presets with embedded `300 DPI` PNG/JPEG metadata.
- **Bilingual & Dual Theme:** Complete **English** and **Turkish** UI (100% key parity test) and **Light (Cyclorama Daylight)** / **Dark (Darkroom Slate)** themes.

## Screenshots

| Mockup Studio (Light · EN · T-Shirt) | Mockup Studio (Dark · TR · Mug) |
|---|---|
| ![MockupForge Light EN](docs/screenshots/studio-light-en.png) | ![MockupForge Dark TR](docs/screenshots/studio-dark-tr.png) |

| Angled 3D Perspective Poster |
|---|
| ![MockupForge Poster](docs/screenshots/studio-poster-perspective.png) |

## Quick Start

```bash
pip install -r requirements.txt
python -m mockupforge.server
```
Open `http://127.0.0.1:47850` in your browser.

### Run Pixel-Level & API Tests
```bash
python -m pytest -v
```

### Build Portable Package
```bash
python scripts/package.py
```

## License

MIT — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
