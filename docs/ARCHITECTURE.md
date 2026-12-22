# Architecture

```
mockupforge/web/        browser interface, no build step
  app.js                studio, batch, page
  creator.js            own templates
  common.js             translations, requests, uploads, canvas with four corners
        | HTTP on 127.0.0.1
mockupforge/server.py   routes, checks of every request, no image code
mockupforge/jobs.py     uploads in memory, one background batch at a time
mockupforge/batch.py    designs x templates x colors, file names, ZIP or folder
mockupforge/library.py  templates from photos, .mfpack
mockupforge/engine.py   image pipeline
mockupforge/templates.py  the five drawn templates
mockupforge/images.py   decoding of untrusted pictures
mockupforge/models.py   data classes and presets
```

`engine`, `templates`, `library` and `batch` do not know the server and can be used from Python.

## Image pipeline

A template is a base picture plus a product mask, a placement mask, and maps for displacement, shadow and highlight (`TemplateAssets`). Drawn and photo templates give the same structure.

1. **Recolor** inside the product mask: new color × brightness ÷ brightness of the unshaded product (`recolor_reference`). Pixels outside the mask stay identical.
2. **Flatten the layers** in the plane of the surface.
3. **Cylinder curve**: arcsine foreshortening and a slight bow.
4. **Perspective**: eight coefficients from the four corners, solved with NumPy, applied by Pillow. Corners must form a convex, clockwise shape.
5. **Displacement** along the fold map, skipped for smooth products.
6. **Composite**: placement mask, shadow (multiply), highlight (screen).
7. **Export**: extend or crop to the exact size, encode with DPI (PNG `pHYs`, JPEG `JFIF`, WebP EXIF).

Steps 3, 5 and 6 work on premultiplied color, so soft edges do not turn dark. They process 256 rows at a time, and steps 5 and 6 only the area covered by artwork.

Exports are rendered in the size they need (`render_size_for`), up to 3000 px for drawn templates and the photo's own size for photo templates.

## Light and folds from a photo

`library._build_assets` measures the brightness on a copy of at most 1000 px. Averages are weighted with the mask, so the background does not leak in. Brightness relative to the bright part of the surface gives shadow and highlight; the difference between a fine and a coarse blur gives the displacement.

## .mfpack

A ZIP with `manifest.json` (format, version, name, corners, curve), `base.png` and optionally `mask.png` and `displacement.png`. Import accepts only these names, limits the unpacked size to 200 MB, reads into memory, checks everything and saves it as new files. Nothing from the archive is written under a name it brings along.

## HTTP interface

| Request | Purpose |
|---|---|
| `GET /api/meta` | templates, presets, colors, limits |
| `POST /api/assets` | upload a picture, returns its id |
| `POST /api/render` | preview and blank product |
| `POST /api/export` | one file in full size |
| `POST /api/batch`, `GET /api/batch/<id>`, `POST …/cancel`, `GET …/download` | batch job |
| `POST /api/templates`, `POST …/import`, `GET …/<id>/thumb`, `GET …/<id>/export`, `DELETE …/<id>` | own templates |

Errors have a `code`, which the interface translates, and an English `message`.

## Memory

Uploads are kept compressed (up to 400 MB, oldest dropped first; the page uploads again if needed). One full-size render runs at a time. Batches are ordered by template, so a base picture is built once. The ZIP goes to a temporary file.
