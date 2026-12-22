// "My Templates": turn a product photo into a template, and share templates as .mfpack files.
import { $, Picture, Stage, loadImage, notify, notifyError, request, saveUrl, t, withPictures } from "./common.js";
import { reloadTemplates, selectTemplate, showView, state } from "./app.js";

const START_QUAD = [[0.3, 0.3], [0.7, 0.3], [0.7, 0.7], [0.3, 0.7]];
const draft = { photo: null, image: null, mask: null, displacement: null, outline: [] };

let stage;
const maskMode = () => $("tpl-mask-mode").value;

function paint(ctx, width, height) {
  if (!draft.image) return;
  ctx.drawImage(draft.image, 0, 0, width, height);
  if (maskMode() !== "draw" || draft.outline.length === 0) return;
  ctx.fillStyle = "rgba(37, 99, 235, 0.3)";
  ctx.strokeStyle = "#2563eb";
  ctx.lineWidth = 2;
  ctx.beginPath();
  draft.outline.forEach(([x, y]) => ctx.lineTo(x * width, y * height));
  if (draft.outline.length > 2) ctx.closePath();
  ctx.fill();
  ctx.stroke();
  for (const [x, y] of draft.outline) {
    ctx.fillStyle = "#2563eb";
    ctx.fillRect(x * width - 4, y * height - 4, 8, 8);
  }
}

export function renderCreator() {
  $("tpl-photo-name").textContent = draft.photo?.name ?? t("creator.noFile");
  $("tpl-mask-name").textContent = draft.mask?.name ?? t("creator.noFile");
  $("tpl-disp-name").textContent = draft.displacement?.name ?? t("creator.autoFolds");
  $("tpl-mask-image").hidden = maskMode() !== "image";
  $("tpl-mask-draw").hidden = maskMode() !== "draw";
  $("tpl-canvas").hidden = !draft.image;
  $("tpl-placeholder").hidden = Boolean(draft.image);
  $("btn-tpl-save").disabled = !draft.photo;
  $("btn-outline-undo").disabled = draft.outline.length === 0;
  $("btn-outline-clear").disabled = draft.outline.length === 0;
  $("tpl-curve-value").textContent = (Number($("tpl-curve").value) / 100).toFixed(2);
  renderLibrary();
  stage.draw();
}

function renderLibrary() {
  const own = state.templates.filter((x) => x.kind === "user");
  $("tpl-empty").hidden = own.length > 0;
  $("tpl-library").replaceChildren(
    ...own.map((tpl) => {
      const row = document.createElement("li");
      row.className = "library-row";
      const img = document.createElement("img");
      img.src = `/api/templates/${tpl.id}/thumb`;
      img.alt = "";
      const name = document.createElement("span");
      name.className = "library-name";
      name.textContent = tpl.name_en;
      const button = (key, onclick) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-sm";
        btn.textContent = t(key);
        btn.setAttribute("aria-label", `${t(key)}: ${tpl.name_en}`);
        btn.onclick = onclick;
        return btn;
      };
      row.append(
        img,
        name,
        button("creator.use", () => {
          selectTemplate(tpl.id);
          showView("studio");
        }),
        button("creator.export", () => saveUrl(`/api/templates/${tpl.id}/export`, "")),
        button("creator.delete", async () => {
          if (!confirm(t("creator.confirmDelete", { name: tpl.name_en }))) return;
          try {
            await request("DELETE", `/api/templates/${tpl.id}`);
            await reloadTemplates();
          } catch (err) {
            notifyError(err);
          }
        })
      );
      return row;
    })
  );
}

/** Connects a button with its hidden file input. */
function filePicker(buttonId, inputId, chosen) {
  $(buttonId).onclick = () => $(inputId).click();
  $(inputId).onchange = async (e) => {
    const [file] = e.target.files;
    e.target.value = "";
    if (!file) return;
    try {
      await chosen(file);
    } catch (err) {
      notifyError(err);
    }
    renderCreator();
  };
}

async function save(ev) {
  ev.preventDefault();
  const mode = maskMode();
  if (mode === "image" && !draft.mask) return notify(t("creator.maskMissing"), true);
  if (mode === "draw" && draft.outline.length < 3) return notify(t("creator.outlineMissing"), true);
  $("btn-tpl-save").disabled = true;
  try {
    const mask = mode === "image" ? draft.mask : null;
    const res = await withPictures([draft.photo, mask, draft.displacement], () =>
      request("POST", "/api/templates", {
        name: $("tpl-name").value,
        photo_id: draft.photo.id,
        mask_id: mask?.id,
        mask_invert: $("tpl-mask-invert").checked,
        mask_polygon: mode === "draw" ? draft.outline : undefined,
        displacement_id: draft.displacement?.id,
        quad: stage.quad,
        curvature: Number($("tpl-curve").value) / 100
      })
    );
    const created = await res.json();
    Object.assign(draft, { photo: null, image: null, mask: null, displacement: null, outline: [] });
    $("tpl-form").reset();
    await reloadTemplates();
    selectTemplate(created.id);
    showView("studio");
    notify(t("creator.saved", { name: created.name_en }));
  } catch (err) {
    notifyError(err);
    renderCreator();
  }
}

export function initCreator() {
  stage = new Stage($("tpl-canvas"), {
    paint,
    changed: () => {},
    clicked: (point) => {
      if (maskMode() !== "draw" || !draft.image) return;
      draft.outline.push(point);
      renderCreator();
    }
  });
  stage.quad = START_QUAD;

  filePicker("btn-tpl-photo", "input-tpl-photo", async (file) => {
    const picture = new Picture(file);
    await picture.upload(); // The server decides whether the picture can be used
    const url = URL.createObjectURL(file);
    try {
      const image = await loadImage(url);
      const scale = Math.min(1, 1000 / Math.max(image.naturalWidth, image.naturalHeight));
      stage.resize(Math.round(image.naturalWidth * scale), Math.round(image.naturalHeight * scale));
      stage.quad = START_QUAD;
      Object.assign(draft, { photo: picture, image, outline: [] });
      if (!$("tpl-name").value) $("tpl-name").value = file.name.replace(/\.[^.]+$/, "").slice(0, 60);
    } finally {
      URL.revokeObjectURL(url);
    }
  });
  filePicker("btn-tpl-mask", "input-tpl-mask", async (file) => {
    const picture = new Picture(file);
    await picture.upload();
    draft.mask = picture;
  });
  filePicker("btn-tpl-disp", "input-tpl-disp", async (file) => {
    const picture = new Picture(file);
    await picture.upload();
    draft.displacement = picture;
  });
  filePicker("btn-tpl-import", "input-tpl-import", async (file) => {
    const created = await (await request("POST", "/api/templates/import", file)).json();
    await reloadTemplates();
    notify(t("creator.imported", { name: created.name_en }));
  });

  $("tpl-mask-mode").onchange = renderCreator;
  $("tpl-curve").oninput = renderCreator;
  $("btn-outline-undo").onclick = () => {
    draft.outline.pop();
    renderCreator();
  };
  $("btn-outline-clear").onclick = () => {
    draft.outline = [];
    renderCreator();
  };
  $("tpl-form").onsubmit = save;
}
