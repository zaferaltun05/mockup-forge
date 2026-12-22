# MockupForge — Architectural Decisions

## ADR-001: Python (Pillow + NumPy) + Zero-Build Local Web UI
- **Context:** The project should show image processing in Python and stay light enough to start without a build step.
- **Decision:** Implement the entire rendering, perspective homography, cylindrical projection, displacement remapping, recoloring, and batch export engine in pure Python + NumPy + Pillow, served by stdlib `ThreadingHTTPServer` to a clean HTML5 Canvas / ES module Atelier Photostudio UI.
- **Consequences:**
  - Minimal runtime footprint (only `Pillow` and `numpy`), instant startup, zero native C++ build friction.
  - Deterministic pixel-level testing with `pytest` + NumPy array assertions.

## ADR-002: Procedurally Drawn Studio Product Templates
- **Decision:** Generate all 5 product templates (`tshirt`, `mug`, `tote`, `poster`, `pillow`) procedurally at arbitrary resolution with clean studio lighting, masks, and displacement maps.
- **Rationale:** Guarantees 100% original, license-clean visual assets with zero third-party stock photo copyright risk and mathematically exact masks/displacement maps at any canvas size.

## ADR-003: Photo templates share the pipeline of the drawn ones
- **Decision:** A template from a photo is turned into the same `TemplateAssets` as a drawn one: base picture, masks and maps. Folds and light are measured in the photo unless a displacement map is given.
- **Consequences:** Preview, export and batch have no special cases. Photos with uneven light give weaker results.

## ADR-004: Uploads by id, batches as jobs
- **Decision:** The browser uploads each picture once and refers to it by id. Batches run in the background and are polled.
- **Rationale:** Sending the artwork with every slider move was slow and limited a whole batch to one request. Jobs make progress, cancelling and error lists possible.
