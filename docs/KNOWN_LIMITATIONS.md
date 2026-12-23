# Known Limitations

- **Python is required.** There is no stand-alone program file yet.
- **The built-in templates are drawings**, not photographs. For photorealistic pictures use your own product photo.
- **Drawn templates are rendered up to 3000 px.** Larger own sizes (up to 4000 px) are enlarged from that. Photo templates are never rendered larger than the photo; larger exports are enlarged.
- **Saved photos are reduced** to 4096 px on the long side.
- **One surface per template.** Artwork on two sides of a box needs two templates. Curved surfaces are cylinders; there is no free mesh.
- **Masks have no brush.** Draw an outline or use a mask picture made elsewhere.
- **Extending the background repeats the edge pixels.** This suits plain backdrops; with a photo, crop instead.
- **Colors are treated as sRGB.** Embedded color profiles and CMYK profiles are not converted.
- **Exports are opaque.** The product cannot be exported without its background.
- **Limits:** pictures up to 40 MB and 80 megapixels, ten layers, 500 outputs per batch, one batch at a time.
- **Settings of the studio are not saved.** Language, theme and own templates are.
- **Tested** on Windows 11 with Python 3.14 and Microsoft Edge. GitHub Actions runs the automatic tests on Windows and Ubuntu with Python 3.11 and 3.14, without the interface check. Not tested: the interface on Linux, macOS, Firefox, Safari, a real phone.
