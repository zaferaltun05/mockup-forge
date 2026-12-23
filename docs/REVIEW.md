# Independent review — MockupForge 1.0.0

Reviewer: claude-2 (did not write the first version, commit `d8610f3`, but wrote the fixes below). Date: 2026-12-23.
Method: reading all code and documents, running tests and package, live requests against a running server, looking at
rendered pictures, driving the interface in Microsoft Edge.

**Verdict: approved, the findings below are fixed.** The fixes themselves have not been read by a second person yet.

The first version passed its 11 tests, and its perspective, transparency and collision handling were sound. The tests did
not cover the problems below.

## Blocking

- **B1. Required features were missing.** The project brief asks for templates made by the user, template import and export,
  masking by the user, layer management and control of size and DPI. None was available; a limitation note moved own
  templates to "v1.1". *Fixed:* `library.py` (photo templates, masks, `.mfpack`), artwork layers, own size, DPI and quality.
- **B2. The "4K 300 DPI" export was an enlarged picture.** 3000×3000 was rendered at 1500 px and scaled up; batches were
  limited to 1600 px. 3000 px is also not 4K. *Fixed:* rendered in the target size, preset renamed.
- **B3. Any website could use the server.** Foreign `Host` and `Origin` and `text/plain` bodies got `200`. *Fixed:* `403` and
  `415`; tested. The server now refuses to listen on other addresses.

## High

- **H1. Batches lost files without a word.** Designs with the same name, or names that differ only in letters such as
  `çiçek` and `şişek`, got the same file name in the ZIP. *Fixed:* letters are kept, equal names are numbered.
- **H2. Failed batches looked successful.** With an unknown template the answer was `200` and an empty ZIP; single failures
  were not reported. *Fixed:* background job with progress, cancel and error list.
- **H3. Recoloring the poster did not work.** Every color became nearly black, because the brightness was compared with a
  white product; the default view was affected too. *Fixed:* reference brightness per template.
- **H4. Etsy 4:3 and Shopify portrait cut the product off.** The square picture was always cropped, which removed collar and hem of the
  t-shirt. *Fixed:* the background is extended by default for drawn templates.
- **H5. Every slider move sent the whole artwork again** (up to 25 MB), and answers could arrive in the wrong order, so
  an old preview could stay on screen. *Fixed:* one upload per picture, one preview at a time, the latest values last.

## Medium and low

- Large renders were kept in a cache of 16 (about 150 MB each at 3000 px). The cache is now bounded.
- Soft edges of artwork turned dark after curve and displacement. Now calculated on premultiplied color.
- The mug handle was not attached to the mug; the poster frame had jagged edges.
- Impossible corner shapes gave "Singular matrix" or a mirrored picture. They are refused, and corners cannot be dragged there.
- The size of a picture was checked only after unpacking it. Phone photos appeared turned.
- Unknown presets silently became another preset.
- Messages, color names, alignment letters and the batch template list were English in the Turkish interface. Changing
  the language also replaced the list of added designs with the hint about the emblem.
- Sliders had no names for screen readers, corners could not be moved with the keyboard, language and theme were forgotten.
- The fold slider did nothing for mug and poster; it is now disabled there with a reason.
- The package started only if Pillow and NumPy happened to be installed, and its README pointed to missing files.
  There is now a launcher that asks and installs, and a smoke test. The wheel had no web files and could not be built.
- Documents claimed more than was true. They were rewritten.

## Checks after the fixes

| Check | Result |
|---|---|
| `python -m pytest` | 61 passed |
| `scripts/ui-check.mjs` in Microsoft Edge | 10 flows passed: layers, corners, colors, export, own template, batch, cancel; no text below 4.5:1, cut off or untranslated in 3 views × 2 languages × 2 themes × 1440 and 390 px |
| `scripts/package.py`, `scripts/smoke_package.py` | the ZIP starts from an empty folder and renders |
| `start-mockupforge.cmd` in an empty folder with an environment without Pillow and NumPy | asks, installs, starts |
| `pip wheel .` | builds, contains the web files |
| 15 outputs of 3000×3000 | 37 s, peak memory 1168 MB (target 1.2 GB) |
| Clean clone | tests, package, smoke test and interface check repeated, passed |

## Not tested

Linux, macOS, Python 3.11 to 3.13, Firefox, Safari, a real phone (only its window width), the GitHub Actions workflow, and
real product photos: the photo templates were checked with generated pictures.

## Open

See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md). Compared with the planning document, a free mesh for curved surfaces, a
mask brush, exports without background, template search and undo are not included.

## Release audit, 2026-12-23

By claude-2 before the first publication: malformed values were sent to every route of the running program, and the package,
the dependencies and the Git history were checked. Found and fixed, each with a test that fails on the old code:

- A damaged `.mfpack` file (broken compressed data, or a manifest nested too deeply) ended in an internal error.
- *Cancel* was answered before the request had been read completely; Windows could then drop the answer.
