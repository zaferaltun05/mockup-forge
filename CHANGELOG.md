# Changelog

## [1.0.0] - 2026-12-23

First version.

### Added
- Five drawn product templates and templates from own photos, with masks, automatic folds and light, and `.mfpack` import and export.
- Image pipeline: perspective, cylinder curve, displacement, recoloring, shadow and highlight.
- Up to ten artwork layers with order, visibility, opacity and placement.
- Batch matrix as ZIP with progress, cancel and error list.
- Presets for Etsy and Shopify, own size, DPI and quality; PNG, JPEG and WebP.
- English and Turkish interface, light and dark theme, keyboard control of the corners.
- Pillow 13 or newer is required, because older versions have known security problems with crafted pictures.
- Windows launcher, package and smoke test, CI workflow.

### Fixed before the first release
- A damaged `.mfpack` file ended in an internal error instead of a message.
- On Windows the answer to *Cancel* of a batch could be lost.
