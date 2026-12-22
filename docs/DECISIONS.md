# MockupForge — Architectural Decisions

## ADR-001: Python (Pillow + NumPy) + Zero-Build Local Web UI
- **Context:** `PROJECT_TRACKER.md` recommended `Python (Pillow, NumPy) + web arayüz` for MockupForge to showcase Python computer graphics / numerical imaging alongside C#/.NET (FlowDesk) and TypeScript/React (StreamPanel).
- **Decision:** Implement the entire rendering, perspective homography, cylindrical projection, displacement remapping, recoloring, and batch export engine in pure Python + NumPy + Pillow, served by stdlib `ThreadingHTTPServer` to a clean HTML5 Canvas / ES module Atelier Photostudio UI.
- **Consequences:**
  - Minimal runtime footprint (only `Pillow` and `numpy`), instant startup, zero native C++ build friction.
  - Deterministic pixel-level testing with `pytest` + NumPy array assertions.

## ADR-002: Procedurally Drawn Studio Product Templates
- **Decision:** Generate all 5 product templates (`tshirt`, `mug`, `tote`, `poster`, `pillow`) procedurally at arbitrary resolution with clean studio lighting, masks, and displacement maps.
- **Rationale:** Guarantees 100% original, license-clean visual assets with zero third-party stock photo copyright risk and mathematically exact masks/displacement maps at any canvas size.
