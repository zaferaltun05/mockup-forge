# Contributing to MockupForge

1. Fork the repository and create a feature branch from `main`.
2. Install dependencies: `pip install -r requirements.txt pytest`
3. Keep image processing logic in `mockupforge/` independent from the web UI in `mockupforge/web/`.
4. Add pixel-level tests in `tests/` for any new warp, shading, or export behavior.
5. Keep `mockupforge/web/locales/en.json` and `tr.json` with the same keys; a test checks this.
6. Run `python -m pytest` before submitting a pull request, and `scripts/ui-check.mjs` after changes to the interface.
