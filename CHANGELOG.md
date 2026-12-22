# Changelog

## [1.0.0] - 2026-12-23

### Added
- 5 custom-drawn procedural studio product templates (`tshirt`, `mug`, `tote`, `poster`, `pillow`) with masks, fabric/ceramic shading, and displacement maps.
- Core rendering engine (`mockupforge/engine.py`) with 4-corner perspective homography, cylindrical warp, bilinear displacement map remapping, luminance-preserving product recoloring, and Multiply/Screen lighting layers.
- Non-destructive batch matrix generator (`mockupforge/batch.py`) supporting `N × M × K` ZIP and collision-safe folder export.
- High-resolution export presets for Etsy (`2700×2025`, `2000×2000`), Shopify (`2048×2048`, `1600×2000`), and 4K (`3000×3000`) with PNG/JPEG `300 DPI` metadata and WebP support.
- Local-first `127.0.0.1` HTTP server and Atelier Photostudio web UI with interactive perspective handles, Before/After split curtain, EN/TR localization, and Light/Dark themes.
- 11 automated pixel-level, batch/export, localization, and HTTP integration tests (`pytest`).
- GitHub Actions CI workflow and portable `.zip` packaging script with `SHA256SUMS.txt`.
