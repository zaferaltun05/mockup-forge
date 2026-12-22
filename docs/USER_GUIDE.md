# User Guide

Start the program as described in the [README](../README.md). The language and theme buttons are at the top right.

## Mockup Studio

1. Choose a product on the left.
2. Click **Add Artwork** and choose one or more PNG, JPEG or WebP files. The first one replaces the built-in emblem; further ones become layers. The top layer is at the top of the list. Use the checkbox to hide a layer, the arrows to reorder and × to remove it.
3. Click a layer name to select it. **Selected Artwork** on the right changes its fit, position, size, rotation and opacity.
4. Drag the four corners if the artwork should sit elsewhere or in another perspective. With the keyboard: focus the picture, choose a corner with `1`–`4`, move it with the arrow keys, faster with `Shift`. Shapes that cannot be a flat surface are not accepted.
5. **Product and Light** changes the product color, the cylinder curve, how strongly the artwork follows folds, and shadow and highlight on the artwork. The checkboxes switch a color, shadow or highlight off without losing the setting.
6. **Before / After** uncovers the blank product.
7. Choose a size under **Output** and click **Download Mockup**.

### Size and proportions

The drawn templates are square. For another shape, *Keep all, extend background* continues the backdrop at the sides, and *Fill and crop* cuts off what does not fit. *Automatic* extends drawn templates and crops photos.

DPI does not change the number of pixels. It only tells print programs how large the picture is meant to be.

## My Templates

1. Choose a photo of a blank product. Even light and a product that fills most of the picture work best.
2. Drag the four corners to the area where artwork should appear.
3. Add a product mask if artwork must not run over the edge or the product should be recolored:
   - *Draw an outline*: click around the product.
   - *Use a mask picture*: white (or opaque) is product, black (or transparent) is not. *Invert mask* swaps this.
4. Folds are found in the photo automatically. You can use your own displacement map instead: medium gray does not move the artwork, lighter and darker areas move it in opposite directions.
5. Save. The template opens in the studio and is available for batches.

**Export** writes a `.mfpack` file with everything the template needs; **Import .mfpack** adds it on another computer. Your original photo file is only read, never changed.

## Batch Matrix

Add designs, tick templates and colors, choose the output and click **Generate ZIP**. Size, position and light come from the layer selected in the studio. Each template uses its own corners and curve. Templates without a mask are rendered once, because their color cannot change.

Files are named `design_template_color`. Designs with the same name get a number. If a single output fails, it is listed and the others continue. **Cancel** stops after the current picture; no ZIP is created then.

## Where data is stored

Own templates are in `%LOCALAPPDATA%\MockupForge\templates` on Windows and `~/.local/share/mockupforge/templates` elsewhere. `MOCKUPFORGE_DATA_DIR` changes the folder. Added artwork stays in memory until the program ends.
