import {
  $, ApiError, Picture, Stage, loadCatalogs, limits, loadImage, locale, localName, notify, notifyError, request,
  saveResponse, saveUrl, t, translatePage, withPictures
} from "./common.js";
import { initCreator, renderCreator } from "./creator.js";

const SAMPLE_NAME = "sample-emblem.png";
const EXTENSIONS = { PNG: "png", JPEG: "jpg", WEBP: "webp" };

const newLayer = (picture) => ({
  picture, // null: the built-in emblem
  visible: true,
  opacity: 1,
  fit: "contain",
  align_x: "center",
  align_y: "center",
  scale: 0.88,
  rotation_deg: 0,
  offset_x: 0,
  offset_y: 0
});

export const state = {
  theme: "light",
  templates: [],
  presets: [],
  swatches: [],
  templateId: "tshirt",
  layers: [newLayer(null)], // Bottom first
  selected: 0,
  color: null, // null: the product as it is
  curvature: 0,
  displacement: 8,
  shadow: 0.55,
  highlight: 0.3,
  show: { color: true, shadow: true, highlight: true },
  split: 100,
  after: null,
  before: null,
  batchPictures: [],
  jobId: null
};

const template = () => state.templates.find((x) => x.id === state.templateId) ?? state.templates[0];
const layer = () => state.layers[state.selected];

function remember(key, value) {
  try {
    localStorage.setItem(`mockupforge.${key}`, value);
  } catch {
    // Storage can be switched off in the browser; the choice then lasts until the page is closed.
  }
}

function recall(key) {
  try {
    return localStorage.getItem(`mockupforge.${key}`);
  } catch {
    return null;
  }
}

// --- Preview --------------------------------------------------------------------------------------

const stage = new Stage($("stage-canvas"), {
  changed: () => requestRender(),
  paint(ctx, width, height) {
    if (!state.after) return;
    const splitX = Math.round((state.split / 100) * width);
    ctx.drawImage(state.before, 0, 0, width, height);
    if (splitX > 0) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, splitX, height);
      ctx.clip();
      ctx.drawImage(state.after, 0, 0, width, height);
      ctx.restore();
    }
    if (state.split < 100) {
      ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--accent");
      ctx.fillRect(splitX - 1.5, 0, 3, height);
    }
  }
});

function renderBody() {
  return {
    template_id: state.templateId,
    layers: state.layers.map(({ picture, ...placement }) => ({ ...placement, asset_id: picture?.id ?? "sample" })),
    quad: stage.quad,
    curvature: state.curvature,
    displacement_strength: state.displacement,
    shadow_opacity: state.show.shadow ? state.shadow : 0,
    highlight_opacity: state.show.highlight ? state.highlight : 0,
    product_color: state.show.color ? state.color : null
  };
}

const layerPictures = () => state.layers.map((x) => x.picture);

// One preview is computed at a time. Changes made meanwhile lead to one more run with the latest values.
let rendering = false;
let renderAgain = false;
async function requestRender() {
  if (rendering) {
    renderAgain = true;
    return;
  }
  rendering = true;
  $("stage-canvas").setAttribute("aria-busy", "true");
  try {
    do {
      renderAgain = false;
      const res = await withPictures(layerPictures(), () => request("POST", "/api/render", renderBody()));
      const data = await res.json();
      const [after, before] = await Promise.all([loadImage(data.image_b64), loadImage(data.before_b64)]);
      Object.assign(state, { after, before });
      stage.resize(data.width, data.height);
      stage.draw();
    } while (renderAgain);
  } catch (err) {
    notifyError(err);
  } finally {
    rendering = false;
    $("stage-canvas").setAttribute("aria-busy", "false");
  }
}

// --- Templates and colors ---------------------------------------------------------------------------

export function selectTemplate(id) {
  state.templateId = state.templates.some((x) => x.id === id) ? id : state.templates[0].id;
  const tpl = template();
  stage.quad = tpl.default_quad.map((p) => [...p]);
  state.curvature = tpl.default_curvature;
  if (!tpl.supports_recolor) state.color = null;
  renderStudio();
  requestRender();
}

function renderTemplateList() {
  $("template-list").replaceChildren(
    ...state.templates.map((tpl) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tpl-card";
      btn.setAttribute("aria-pressed", String(tpl.id === state.templateId));
      const img = document.createElement("img");
      img.src = `/api/templates/${tpl.id}/thumb`;
      img.alt = "";
      const name = document.createElement("span");
      name.className = "tpl-name";
      name.textContent = localName(tpl);
      btn.append(img, name);
      btn.onclick = () => selectTemplate(tpl.id);
      return btn;
    })
  );
}

function renderSwatches() {
  const enabled = template().supports_recolor;
  const button = (name, hex) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = hex ? "swatch" : "btn btn-sm";
    if (hex) btn.style.background = hex;
    else btn.textContent = name;
    btn.title = name;
    btn.setAttribute("aria-label", name);
    btn.setAttribute("aria-pressed", String(state.color === hex));
    btn.disabled = !enabled;
    btn.onclick = () => setColor(hex);
    return btn;
  };
  $("swatch-row").replaceChildren(
    button(t("studio.originalColor"), null),
    ...state.swatches.map((sw) => button(localName(sw), sw.hex))
  );
  $("inp-color").disabled = !enabled;
  if (state.color) $("inp-color").value = state.color.toLowerCase();
  $("note-recolor").hidden = enabled;
}

function setColor(hex) {
  state.color = hex;
  renderSwatches();
  requestRender();
}

// --- Artwork layers ---------------------------------------------------------------------------------

function renderLayers() {
  const icon = (label, text, disabled, onclick) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-icon";
    btn.textContent = text;
    btn.title = label;
    btn.setAttribute("aria-label", label);
    btn.disabled = disabled;
    btn.onclick = onclick;
    return btn;
  };
  const move = (from, to) => {
    const [moved] = state.layers.splice(from, 1);
    state.layers.splice(to, 0, moved);
    state.selected = to;
    layersChanged();
  };
  const rows = state.layers.map((item, i) => {
    const name = item.picture?.name ?? SAMPLE_NAME;
    const row = document.createElement("li");
    row.className = "layer";
    row.classList.toggle("active", i === state.selected);
    const visible = document.createElement("input");
    visible.type = "checkbox";
    visible.checked = item.visible;
    visible.setAttribute("aria-label", t("layers.visible", { name }));
    visible.onchange = () => {
      item.visible = visible.checked;
      requestRender();
    };
    const select = document.createElement("button");
    select.type = "button";
    select.className = "layer-name";
    select.textContent = name;
    select.title = name;
    select.setAttribute("aria-pressed", String(i === state.selected));
    select.onclick = () => {
      state.selected = i;
      renderStudio();
    };
    row.append(
      visible,
      select,
      icon(t("layers.up", { name }), "↑", i === state.layers.length - 1, () => move(i, i + 1)),
      icon(t("layers.down", { name }), "↓", i === 0, () => move(i, i - 1)),
      icon(t("layers.remove", { name }), "×", false, () => {
        state.layers.splice(i, 1);
        state.selected = Math.max(0, Math.min(state.selected, state.layers.length - 1));
        layersChanged();
      })
    );
    return row;
  });
  $("layer-list").replaceChildren(...rows.reverse()); // The top layer is listed first
  $("layer-empty").hidden = rows.length > 0;
}

function layersChanged() {
  renderStudio();
  requestRender();
}

function addLayers(pictures) {
  const room = limits.layers - state.layers.length;
  if (pictures.length > room) notify(t("layers.limit", { count: limits.layers }), true);
  for (const picture of pictures.slice(0, Math.max(0, room))) state.layers.push(newLayer(picture));
  state.selected = Math.max(0, state.layers.length - 1);
  layersChanged();
}

$("btn-upload-design").onclick = () => $("input-design-file").click();
$("input-design-file").onchange = async (e) => {
  const pictures = Array.from(e.target.files, (file) => new Picture(file));
  e.target.value = ""; // So the same file can be chosen again
  const good = [];
  for (const picture of pictures) {
    try {
      await picture.upload();
      good.push(picture);
    } catch (err) {
      notify(err instanceof ApiError ? `${picture.name}: ${err.message}` : t("error.offline"), true);
    }
  }
  if (good.length === 0) return;
  // The emblem is only a placeholder until the first own artwork arrives.
  if (state.layers.length === 1 && !state.layers[0].picture) state.layers = [];
  addLayers(good);
};
$("btn-sample-design").onclick = () => addLayers([null]);

// --- Controls ---------------------------------------------------------------------------------------

// [element, read, write, text]; the first group belongs to the selected layer, the second to the product.
const percent = (v) => `${Math.round(v * 100)}%`;
const layerControls = [
  ["rng-opacity", () => layer().opacity * 100, (v) => (layer().opacity = v / 100), () => percent(layer().opacity)],
  ["rng-scale", () => layer().scale * 100, (v) => (layer().scale = v / 100), () => percent(layer().scale)],
  ["rng-rot", () => layer().rotation_deg, (v) => (layer().rotation_deg = v), () => `${layer().rotation_deg}°`],
  ["rng-off-x", () => layer().offset_x * 100, (v) => (layer().offset_x = v / 100), () => percent(layer().offset_x)],
  ["rng-off-y", () => layer().offset_y * 100, (v) => (layer().offset_y = v / 100), () => percent(layer().offset_y)]
];
const productControls = [
  ["rng-curve", () => state.curvature * 100, (v) => (state.curvature = v / 100), () => state.curvature.toFixed(2)],
  ["rng-disp", () => state.displacement, (v) => (state.displacement = v), () => `${state.displacement} px`],
  ["rng-shadow", () => state.shadow * 100, (v) => (state.shadow = v / 100), () => percent(state.shadow)],
  ["rng-hi", () => state.highlight * 100, (v) => (state.highlight = v / 100), () => percent(state.highlight)]
];
const choices = [["sel-fit", "fit"], ["sel-align-x", "align_x"], ["sel-align-y", "align_y"]];

const showValue = ([id, , , text]) => {
  $(id).parentElement.querySelector("output").textContent = text();
};
for (const control of [...layerControls, ...productControls]) {
  $(control[0]).oninput = (e) => {
    control[2](Number(e.target.value));
    showValue(control);
    requestRender();
  };
}
for (const [id, key] of choices) {
  $(id).onchange = (e) => {
    layer()[key] = e.target.value;
    requestRender();
  };
}
for (const key of ["color", "shadow", "highlight"]) {
  $(`chk-${key}`).onchange = (e) => {
    state.show[key] = e.target.checked;
    requestRender();
  };
}
$("inp-color").oninput = (e) => setColor(e.target.value.toUpperCase());

function renderStudio() {
  renderTemplateList();
  renderSwatches();
  renderLayers();
  $("artwork-controls").disabled = state.layers.length === 0;
  for (const control of state.layers.length ? [...layerControls, ...productControls] : productControls) {
    $(control[0]).value = control[1]();
    showValue(control);
  }
  if (state.layers.length) for (const [id, key] of choices) $(id).value = layer()[key];
  $("rng-disp").disabled = !template().has_folds;
  $("note-folds").hidden = template().has_folds;
}

$("chk-handles").onchange = (e) => {
  stage.showHandles = e.target.checked;
  stage.draw();
};
$("rng-split").oninput = (e) => {
  state.split = Number(e.target.value);
  stage.draw();
};
$("btn-reset-quad").onclick = () => {
  stage.quad = template().default_quad.map((p) => [...p]);
  requestRender();
};

// --- Export -----------------------------------------------------------------------------------------

/** Output settings exist twice, in the studio ("out") and in the batch view ("batch"). */
function outputSettings(prefix) {
  const settings = { preset_id: $(`${prefix}-preset`).value, framing: $(`${prefix}-framing`).value };
  if (settings.preset_id !== "custom") return settings;
  for (const [key, id] of [["custom_width", "width"], ["custom_height", "height"], ["dpi", "dpi"], ["quality", "quality"]]) {
    const input = $(`${prefix}-${id}`);
    if (!input.reportValidity()) return null;
    settings[key] = Number(input.value);
  }
  settings.format = $(`${prefix}-format`).value;
  return settings;
}

const outputFormat = (settings) =>
  settings.format ?? state.presets.find((p) => p.id === settings.preset_id).format;

function renderPresets() {
  for (const prefix of ["out", "batch"]) {
    const select = $(`${prefix}-preset`);
    const current = select.value || (prefix === "out" ? "etsy_square" : "web_preview");
    select.replaceChildren(
      ...state.presets.map((p) => new Option(`${t(`preset.${p.id}`)} — ${p.width}×${p.height}, ${p.format}, ${p.dpi} DPI`, p.id)),
      new Option(t("preset.custom"), "custom")
    );
    select.value = current;
    select.onchange = () => ($(`${prefix}-custom`).hidden = select.value !== "custom");
  }
}

$("btn-export").onclick = async (e) => {
  const button = e.currentTarget;
  const settings = outputSettings("out");
  if (!settings) return;
  button.disabled = true;
  notify(t("studio.exporting"));
  try {
    const res = await withPictures(layerPictures(), () => request("POST", "/api/export", { ...renderBody(), ...settings }));
    await saveResponse(res, `mockupforge-${state.templateId}-${settings.preset_id}.${EXTENSIONS[outputFormat(settings)]}`);
    notify(t("studio.exported"));
  } catch (err) {
    notifyError(err);
  } finally {
    button.disabled = false;
  }
};

// --- Batch ------------------------------------------------------------------------------------------

const checked = (id) => Array.from($(id).querySelectorAll("input:checked"), (x) => x.value);

function checkList(id, items, defaults) {
  const before = $(id).childElementCount ? checked(id) : defaults;
  $(id).replaceChildren(
    ...items.map(([value, text]) => {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = value;
      box.checked = before.includes(value);
      box.onchange = updateBatchCount;
      label.append(box, text);
      return label;
    })
  );
}

function batchCount() {
  const designs = Math.max(1, state.batchPictures.length);
  const colors = checked("batch-colors").length;
  return checked("batch-templates").reduce((sum, id) => {
    const recolorable = state.templates.find((x) => x.id === id).supports_recolor;
    return sum + designs * (recolorable ? colors : Math.min(1, colors));
  }, 0);
}

function updateBatchCount() {
  const count = batchCount();
  $("batch-count").textContent = count;
  $("btn-batch-run").disabled = state.jobId !== null || count === 0 || count > limits.outputs;
  $("batch-limit").hidden = count <= limits.outputs;
  $("batch-limit").textContent = t("error.too_many_outputs", { count: limits.outputs });
}

function renderBatch() {
  checkList("batch-templates", state.templates.map((x) => [x.id, localName(x)]), ["tshirt", "mug"]);
  checkList(
    "batch-colors",
    [["original", t("studio.originalColor")], ...state.swatches.map((x) => [x.hex, localName(x)])],
    ["original", "#1F3552"]
  );
  $("batch-designs").textContent = state.batchPictures.length
    ? state.batchPictures.map((x) => x.name).join(", ")
    : t("batch.noDesigns");
  $("btn-batch-clear").hidden = state.batchPictures.length === 0;
  updateBatchCount();
}

$("btn-batch-add").onclick = () => $("input-batch-files").click();
$("input-batch-files").onchange = (e) => {
  state.batchPictures.push(...Array.from(e.target.files, (file) => new Picture(file)));
  e.target.value = "";
  renderBatch();
};
$("btn-batch-clear").onclick = () => {
  state.batchPictures = [];
  renderBatch();
};

$("btn-batch-run").onclick = async () => {
  const settings = outputSettings("batch");
  if (!settings) return;
  state.jobId = "starting";
  updateBatchCount();
  $("batch-errors").replaceChildren();
  $("batch-progress").hidden = false;
  $("batch-bar").removeAttribute("value");
  $("batch-status").textContent = t("batch.uploading");
  try {
    const { picture: _, visible: __, opacity, ...placement } = layer() ?? newLayer(null);
    const start = () =>
      request("POST", "/api/batch", {
        ...placement,
        design_opacity: opacity,
        displacement_strength: state.displacement,
        shadow_opacity: state.show.shadow ? state.shadow : 0,
        highlight_opacity: state.show.highlight ? state.highlight : 0,
        ...settings,
        designs: state.batchPictures.map((p) => ({ name: p.name.replace(/\.[^.]+$/, ""), asset_id: p.id })),
        template_ids: checked("batch-templates"),
        colors: checked("batch-colors")
      });
    let job = await (await withPictures(state.batchPictures, start)).json();
    state.jobId = job.id;
    $("btn-batch-cancel").disabled = false;
    while (["queued", "running"].includes(job.status)) {
      showJob(job);
      await new Promise((resolve) => setTimeout(resolve, 400));
      job = await (await request("GET", `/api/batch/${job.id}`)).json();
    }
    showJob(job);
    if (job.status === "done") saveUrl(`/api/batch/${job.id}/download`, "mockupforge-batch.zip");
  } catch (err) {
    $("batch-progress").hidden = true;
    notifyError(err);
  } finally {
    state.jobId = null;
    $("btn-batch-cancel").disabled = true;
    updateBatchCount();
  }
};

$("btn-batch-cancel").onclick = async (e) => {
  e.currentTarget.disabled = true;
  try {
    await request("POST", `/api/batch/${state.jobId}/cancel`, {});
  } catch (err) {
    notifyError(err);
  }
};

function showJob(job) {
  $("batch-bar").max = job.total;
  $("batch-bar").value = job.completed + job.failed;
  $("batch-status").textContent = t(`batch.${job.status}`, job);
  $("batch-errors").replaceChildren(
    ...job.errors.map(({ filename, message }) => {
      const row = document.createElement("li");
      row.textContent = filename ? `${filename}: ${message}` : message;
      return row;
    })
  );
}

// --- Page -------------------------------------------------------------------------------------------

export function showView(name) {
  for (const tab of document.querySelectorAll(".nav-tab")) {
    if (tab.dataset.tab === name) tab.setAttribute("aria-current", "page");
    else tab.removeAttribute("aria-current");
  }
  for (const view of document.querySelectorAll("[data-view]")) view.hidden = view.dataset.view !== name;
  if (name === "studio") stage.draw();
}

function renderAll() {
  document.documentElement.dataset.theme = state.theme;
  translatePage();
  $("btn-lang").textContent = locale.lang === "en" ? "TR" : "EN";
  $("btn-theme").textContent = t(state.theme === "light" ? "theme.dark" : "theme.light");
  renderPresets();
  renderStudio();
  renderBatch();
  renderCreator();
  stage.draw();
}

/** Reads the templates again after one was created, imported or deleted. */
export async function reloadTemplates() {
  state.templates = (await (await request("GET", "/api/meta")).json()).templates;
  if (!state.templates.some((x) => x.id === state.templateId)) selectTemplate("tshirt");
  renderAll();
}

for (const tab of document.querySelectorAll(".nav-tab")) tab.onclick = () => showView(tab.dataset.tab);
$("btn-lang").onclick = () => {
  locale.lang = locale.lang === "en" ? "tr" : "en";
  remember("lang", locale.lang);
  renderAll();
};
$("btn-theme").onclick = () => {
  state.theme = state.theme === "light" ? "dark" : "light";
  remember("theme", state.theme);
  renderAll();
};

async function init() {
  await loadCatalogs();
  const meta = await (await request("GET", "/api/meta")).json();
  Object.assign(state, { templates: meta.templates, presets: meta.presets, swatches: meta.swatches });
  Object.assign(limits, meta.limits);
  const params = new URLSearchParams(location.search);
  const lang = params.get("lang") ?? recall("lang") ?? navigator.language.slice(0, 2);
  locale.lang = lang === "tr" ? "tr" : "en";
  state.theme = (params.get("theme") ?? recall("theme")) === "dark" ? "dark" : "light";
  initCreator();
  selectTemplate(params.get("template") ?? "tshirt");
  renderAll();
}

init().catch(notifyError);
