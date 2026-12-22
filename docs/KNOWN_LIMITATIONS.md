# MockupForge — Known Limitations

1. **Procedural Studio Templates:** The 5 built-in templates are procedurally drawn studio renders (no external stock photography) to guarantee 100% clean licensing. Custom user-imported `.mfpack` photo templates are planned for v1.1.
2. **Maximum Input Resolution:** Uploaded images above 150 megapixels or 25 MB request payloads are rejected to protect memory stability.
3. **WebP DPI Metadata:** PNG (`pHYs`) and JPEG (`JFIF`) embed exact physical DPI metadata (`300 DPI`); WebP exports store exact pixel dimensions without a separate DPI header.
