# MockupForge — User Guide

## 1. Launch MockupForge
```bash
pip install -r requirements.txt
python -m mockupforge.server
```
Open `http://127.0.0.1:47850` in your browser.

## 2. Studio Workflow
1. Choose one of the 5 product templates (**Classic Cotton T-Shirt**, **Ceramic Coffee Mug**, **Canvas Tote Bag**, **Angled Framed Poster**, **Square Throw Pillow**) in the left dock.
2. Click **Upload PNG Design** to load your transparent artwork (or test immediately with the built-in emblem).
3. Drag the 4 brass-gold corner handles on the canvas to adjust perspective in real time, or click **Reset Corners**.
4. Use the **Before / After Split** slider to inspect the raw product vs. composited mockup.
5. In the right inspector, pick a **Product Color Swatch** and fine-tune **Fit Mode**, **Alignment**, **Scale**, **Rotation**, **Cylindrical Curve**, **Fabric Fold Displacement**, **Shadow**, and **Highlight**.
6. Pick an **Etsy**, **Shopify**, or **4K 300 DPI** export preset and click **Download High-Res Mockup**.

## 3. Batch Matrix Generation
1. Switch to the **Batch Matrix** tab.
2. Upload one or more PNG designs.
3. Check the desired templates and color variants.
4. Choose an output preset and click **Generate Batch ZIP** to download all `N × M × K` mockups in a single ZIP archive. Original files are never altered.
