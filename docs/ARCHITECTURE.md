# MockupForge — System Architecture

## 1. Layered Design

```
+-------------------------------------------------------------------+
| mockupforge/web/ (Atelier Photostudio Web UI: HTML/CSS/ES Module) |
|  - Interactive HTML5 Canvas 4-corner perspective handle editor    |
|  - Before/After split-screen curtain, EN/TR, Light/Dark themes    |
|  - Batch Matrix Studio (Designs x Templates x Colors -> ZIP)      |
+---------------------------------+---------------------------------+
                                  | Local HTTP (127.0.0.1:47850)
+---------------------------------v---------------------------------+
| mockupforge/server.py (ThreadingHTTPServer)                       |
|  - GET /api/meta, GET /api/template/<id>/thumb                    |
|  - POST /api/render, POST /api/export, POST /api/batch            |
+---------------------------------v---------------------------------+
| mockupforge/ (UI-Independent Image Pipeline)                      |
|  - templates.py: 5 procedural studio products + masks + maps      |
|  - engine.py: homography, cylindrical warp, displacement, recolor |
|  - batch.py: non-destructive N x M x K matrix & collision safety  |
|  - models.py: typed presets (Etsy/Shopify/4K) & swatches          |
+-------------------------------------------------------------------+
```

## 2. Compositing Pipeline
1. **Product Recoloring:** Luminance-preserving tinting applied strictly inside `product_mask`; backdrop pixels (`mask == 0`) remain byte-for-byte identical.
2. **Design Preparation:** RGBA alpha preservation, rotation, `contain`/`cover`/`stretch` fit, 9-point alignment, scale, and XY offset.
3. **Cylindrical Warp:** Horizontal arcsin foreshortening + subtle vertical bow for curved surfaces (ceramic mug, throw pillow).
4. **4-Corner Perspective Homography:** 8-parameter linear system solved via `numpy.linalg.solve` and applied via bicubic `PIL.Image.Transform.PERSPECTIVE`.
5. **Displacement Map Remapping:** NumPy bilinear coordinate remap driven by the template's fabric fold map.
6. **Lighting & Masking:** Clipped to `placement_mask`, modulated by `Multiply` fold shadow map and `Screen` specular highlight map.
7. **High-Res Export:** Aspect-safe Lanczos resize + embedded physical DPI (`300 DPI` PNG `pHYs` / JPEG `JFIF` / WebP).
