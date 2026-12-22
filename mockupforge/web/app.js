const state = {
  lang: "en",
  theme: "light",
  catalogs: {},
  templates: [],
  presets: [],
  swatches: [],
  activeTemplateId: "tshirt",
  designB64: null,
  designName: "sample-emblem.png",
  batchDesigns: [],
  quad: null,
  fit: "contain",
  align_x: "center",
  align_y: "center",
  scale: 0.88,
  rotation_deg: 0,
  curvature: 0.0,
  displacement_strength: 8.0,
  shadow_opacity: 0.55,
  highlight_opacity: 0.30,
  product_color: "#F3F1EC",
  split: 100,
  showHandles: true,
  afterImg: null,
  beforeImg: null,
  draggingHandle: -1
};

const canvas = document.getElementById("stage-canvas");
const ctx = canvas.getContext("2d");

function notify(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(notify._t);
  notify._t = setTimeout(() => (el.hidden = true), 3000);
}

function t(key) {
  return state.catalogs[state.lang]?.[key] ?? state.catalogs.en?.[key] ?? key;
}

function applyTranslations() {
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    el.textContent = t(key);
  });
  document.getElementById("btn-lang").textContent = state.lang === "en" ? "TR" : "EN";
  document.getElementById("btn-theme").textContent = state.theme === "light" ? t("theme.dark") : t("theme.light");
  renderTemplateList();
}

function getActiveTemplate() {
  return state.templates.find((x) => x.id === state.activeTemplateId) || state.templates[0];
}

function renderTemplateList() {
  const list = document.getElementById("template-list");
  list.innerHTML = "";
  for (const tpl of state.templates) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `tpl-card${tpl.id === state.activeTemplateId ? " active" : ""}`;
    const name = state.lang === "tr" ? tpl.name_tr : tpl.name_en;
    btn.innerHTML = `<img src="/api/template/${tpl.id}/thumb" alt="${name}" /><span class="tpl-name">${name}</span>`;
    btn.onclick = () => selectTemplate(tpl.id);
    list.appendChild(btn);
  }
}

function selectTemplate(id) {
  state.activeTemplateId = id;
  const tpl = getActiveTemplate();
  state.quad = tpl.default_quad.map((p) => [...p]);
  state.curvature = tpl.default_curvature;
  state.product_color = tpl.default_color;
  document.getElementById("rng-curve").value = Math.round(state.curvature * 100);
  document.getElementById("val-curve").textContent = state.curvature.toFixed(2);
  renderTemplateList();
  renderSwatches();
  requestRender();
}

function renderSwatches() {
  const row = document.getElementById("swatch-row");
  row.innerHTML = "";
  for (const sw of state.swatches) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `swatch${state.product_color?.toUpperCase() === sw.hex.toUpperCase() ? " active" : ""}`;
    b.style.background = sw.hex;
    b.title = `${sw.name} (${sw.hex})`;
    b.onclick = () => {
      state.product_color = sw.hex;
      renderSwatches();
      requestRender();
    };
    row.appendChild(b);
  }
}

function drawStage() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!state.afterImg) return;

  const splitX = Math.round((state.split / 100) * canvas.width);
  if (state.beforeImg && state.split < 100) {
    ctx.drawImage(state.beforeImg, 0, 0, canvas.width, canvas.height);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, splitX, canvas.height);
    ctx.clip();
    ctx.drawImage(state.afterImg, 0, 0, canvas.width, canvas.height);
    ctx.restore();

    ctx.strokeStyle = state.theme === "dark" ? "#C8922A" : "#9A6B16";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(splitX, 0);
    ctx.lineTo(splitX, canvas.height);
    ctx.stroke();
  } else {
    ctx.drawImage(state.afterImg, 0, 0, canvas.width, canvas.height);
  }

  if (state.showHandles && state.quad) {
    const pts = state.quad.map(([x, y]) => [x * canvas.width, y * canvas.height]);
    ctx.strokeStyle = state.theme === "dark" ? "#C8922A" : "#9A6B16";
    ctx.lineWidth = 2;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < 4; i++) ctx.lineTo(pts[i][0], pts[i][1]);
    ctx.closePath();
    ctx.stroke();
    ctx.setLineDash([]);

    for (const [px, py] of pts) {
      ctx.beginPath();
      ctx.arc(px, py, 8, 0, Math.PI * 2);
      ctx.fillStyle = state.theme === "dark" ? "#C8922A" : "#9A6B16";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#FFFFFF";
      ctx.stroke();
    }
  }
}

let renderTimer = null;
function requestRender() {
  clearTimeout(renderTimer);
  renderTimer = setTimeout(async () => {
    const res = await fetch("/api/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        template_id: state.activeTemplateId,
        design_b64: state.designB64,
        quad: state.quad,
        fit: state.fit,
        align_x: state.align_x,
        align_y: state.align_y,
        scale: state.scale,
        rotation_deg: state.rotation_deg,
        curvature: state.curvature,
        displacement_strength: state.displacement_strength,
        shadow_opacity: state.shadow_opacity,
        highlight_opacity: state.highlight_opacity,
        product_color: state.product_color,
        canvas_size: 800
      })
    });
    const data = await res.json();
    if (!res.ok) {
      notify(data.error || "Render error");
      return;
    }
    const after = new Image();
    const before = new Image();
    let loaded = 0;
    const done = () => {
      loaded += 1;
      if (loaded === 2) {
        state.afterImg = after;
        state.beforeImg = before;
        drawStage();
      }
    };
    after.onload = done;
    before.onload = done;
    after.src = data.image_b64;
    before.src = data.before_b64;
  }, 50);
}

function updateBatchCount() {
  const designsCount = Math.max(1, state.batchDesigns.length);
  const tpls = document.querySelectorAll(".batch-tpl-chk:checked").length;
  const cols = document.querySelectorAll(".batch-col-chk:checked").length;
  document.getElementById("batch-count").textContent = String(designsCount * tpls * cols);
}

async function init() {
  const [en, tr, meta] = await Promise.all([
    fetch("/locales/en.json").then((r) => r.json()),
    fetch("/locales/tr.json").then((r) => r.json()),
    fetch("/api/meta").then((r) => r.json())
  ]);
  state.catalogs = { en, tr };
  state.templates = meta.templates;
  state.presets = meta.presets;
  state.swatches = meta.swatches;

  // Populate presets
  const selPreset = document.getElementById("sel-preset");
  const selBatchPreset = document.getElementById("sel-batch-preset");
  for (const p of state.presets) {
    selPreset.add(new Option(p.name, p.id));
    selBatchPreset.add(new Option(p.name, p.id));
  }
  selPreset.value = "etsy_square";
  selBatchPreset.value = "web_preview";

  // Populate batch checkboxes
  const batchTpls = document.getElementById("batch-template-checks");
  for (const tpl of state.templates) {
    const lbl = document.createElement("label");
    lbl.innerHTML = `<input type="checkbox" class="batch-tpl-chk" value="${tpl.id}" ${tpl.id === "tshirt" || tpl.id === "mug" ? "checked" : ""} /> ${tpl.name_en}`;
    lbl.querySelector("input").onchange = updateBatchCount;
    batchTpls.appendChild(lbl);
  }
  const batchCols = document.getElementById("batch-color-checks");
  for (const sw of state.swatches.slice(0, 5)) {
    const lbl = document.createElement("label");
    lbl.innerHTML = `<input type="checkbox" class="batch-col-chk" value="${sw.hex}" ${sw.hex === "#F3F1EC" || sw.hex === "#1F3552" ? "checked" : ""} /> ${sw.name}`;
    lbl.querySelector("input").onchange = updateBatchCount;
    batchCols.appendChild(lbl);
  }
  updateBatchCount();

  // Check URL params for theme/lang overrides (useful for testing/screenshots)
  const params = new URLSearchParams(window.location.search);
  if (params.get("theme") === "dark") {
    state.theme = "dark";
    document.documentElement.setAttribute("data-theme", "dark");
  }
  if (params.get("lang") === "tr") {
    state.lang = "tr";
  }

  applyTranslations();
  selectTemplate(params.get("template") || "tshirt");
}

// Event bindings
document.querySelectorAll(".nav-tab").forEach((btn) => {
  btn.onclick = () => {
    const target = btn.getAttribute("data-tab");
    document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b === btn));
    document.getElementById("view-studio").style.display = target === "studio" ? "grid" : "none";
    document.getElementById("view-batch").style.display = target === "batch" ? "block" : "none";
  };
});

document.getElementById("btn-lang").onclick = () => {
  state.lang = state.lang === "en" ? "tr" : "en";
  applyTranslations();
};

document.getElementById("btn-theme").onclick = () => {
  state.theme = state.theme === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", state.theme);
  applyTranslations();
  drawStage();
};

document.getElementById("btn-upload-design").onclick = () => document.getElementById("input-design-file").click();
document.getElementById("input-design-file").onchange = (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    state.designB64 = String(reader.result);
    state.designName = file.name;
    document.getElementById("design-filename").textContent = file.name;
    requestRender();
  };
  reader.readAsDataURL(file);
};

document.getElementById("btn-sample-design").onclick = () => {
  state.designB64 = null;
  state.designName = "sample-emblem.png";
  document.getElementById("design-filename").textContent = state.designName;
  requestRender();
};

document.getElementById("chk-handles").onchange = (e) => {
  state.showHandles = e.target.checked;
  drawStage();
};

document.getElementById("rng-split").oninput = (e) => {
  state.split = Number(e.target.value);
  drawStage();
};

document.getElementById("btn-reset-quad").onclick = () => {
  const tpl = getActiveTemplate();
  state.quad = tpl.default_quad.map((p) => [...p]);
  requestRender();
};

document.getElementById("sel-fit").onchange = (e) => {
  state.fit = e.target.value;
  requestRender();
};
document.getElementById("sel-align-x").onchange = (e) => {
  state.align_x = e.target.value;
  requestRender();
};
document.getElementById("sel-align-y").onchange = (e) => {
  state.align_y = e.target.value;
  requestRender();
};

document.getElementById("rng-scale").oninput = (e) => {
  state.scale = Number(e.target.value) / 100;
  document.getElementById("val-scale").textContent = `${e.target.value}%`;
  requestRender();
};
document.getElementById("rng-rot").oninput = (e) => {
  state.rotation_deg = Number(e.target.value);
  document.getElementById("val-rot").textContent = `${e.target.value}°`;
  requestRender();
};
document.getElementById("rng-curve").oninput = (e) => {
  state.curvature = Number(e.target.value) / 100;
  document.getElementById("val-curve").textContent = state.curvature.toFixed(2);
  requestRender();
};
document.getElementById("rng-disp").oninput = (e) => {
  state.displacement_strength = Number(e.target.value);
  document.getElementById("val-disp").textContent = `${e.target.value} px`;
  requestRender();
};
document.getElementById("rng-shadow").oninput = (e) => {
  state.shadow_opacity = Number(e.target.value) / 100;
  document.getElementById("val-shadow").textContent = `${e.target.value}%`;
  requestRender();
};
document.getElementById("rng-hi").oninput = (e) => {
  state.highlight_opacity = Number(e.target.value) / 100;
  document.getElementById("val-hi").textContent = `${e.target.value}%`;
  requestRender();
};

// Interactive 4-corner perspective handle dragging
function getCanvasCoords(ev) {
  const rect = canvas.getBoundingClientRect();
  return [((ev.clientX - rect.left) / rect.width) * canvas.width, ((ev.clientY - rect.top) / rect.height) * canvas.height];
}

canvas.onpointerdown = (ev) => {
  if (!state.showHandles || !state.quad) return;
  const [mx, my] = getCanvasCoords(ev);
  for (let i = 0; i < 4; i++) {
    const px = state.quad[i][0] * canvas.width;
    const py = state.quad[i][1] * canvas.height;
    if (Math.hypot(mx - px, my - py) <= 18) {
      state.draggingHandle = i;
      canvas.setPointerCapture(ev.pointerId);
      return;
    }
  }
};

canvas.onpointermove = (ev) => {
  if (state.draggingHandle < 0 || !state.quad) return;
  const [mx, my] = getCanvasCoords(ev);
  state.quad[state.draggingHandle] = [
    Math.max(0.02, Math.min(0.98, mx / canvas.width)),
    Math.max(0.02, Math.min(0.98, my / canvas.height))
  ];
  drawStage();
  requestRender();
};

canvas.onpointerup = () => {
  state.draggingHandle = -1;
};

// Single high-res export
document.getElementById("btn-export").onclick = async () => {
  notify("Rendering high-resolution mockup...");
  const presetId = document.getElementById("sel-preset").value;
  const res = await fetch("/api/export", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      template_id: state.activeTemplateId,
      preset_id: presetId,
      design_b64: state.designB64,
      quad: state.quad,
      fit: state.fit,
      align_x: state.align_x,
      align_y: state.align_y,
      scale: state.scale,
      rotation_deg: state.rotation_deg,
      curvature: state.curvature,
      displacement_strength: state.displacement_strength,
      shadow_opacity: state.shadow_opacity,
      highlight_opacity: state.highlight_opacity,
      product_color: state.product_color
    })
  });
  if (!res.ok) {
    notify("Export failed.");
    return;
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `mockupforge-${state.activeTemplateId}-${presetId}.${presetId.includes("jpeg") || presetId.includes("listing") || presetId.includes("portrait") ? "jpg" : presetId.includes("shopify_square") ? "webp" : "png"}`;
  a.click();
  URL.revokeObjectURL(url);
  notify("High-resolution mockup downloaded.");
};

// Batch file loader & runner
document.getElementById("input-batch-files").onchange = async (e) => {
  const files = Array.from(e.target.files || []);
  state.batchDesigns = [];
  for (const f of files) {
    const b64 = await new Promise((resolve) => {
      const r = new FileReader();
      r.onload = () => resolve(String(r.result));
      r.readAsDataURL(f);
    });
    state.batchDesigns.push({ name: f.name.replace(/\.[^.]+$/, ""), data_b64: b64 });
  }
  document.getElementById("batch-design-list").textContent =
    state.batchDesigns.length > 0 ? state.batchDesigns.map((d) => d.name).join(", ") : t("batch.noDesigns");
  updateBatchCount();
};

document.getElementById("btn-batch-run").onclick = async () => {
  const template_ids = Array.from(document.querySelectorAll(".batch-tpl-chk:checked")).map((c) => c.value);
  const colors = Array.from(document.querySelectorAll(".batch-col-chk:checked")).map((c) => c.value);
  if (template_ids.length === 0 || colors.length === 0) {
    notify("Select at least 1 template and 1 color.");
    return;
  }
  notify("Generating batch ZIP archive...");
  const res = await fetch("/api/batch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      designs: state.batchDesigns,
      template_ids,
      colors,
      preset_id: document.getElementById("sel-batch-preset").value,
      fit: state.fit,
      align_x: state.align_x,
      align_y: state.align_y,
      scale: state.scale,
      displacement_strength: state.displacement_strength,
      shadow_opacity: state.shadow_opacity,
      highlight_opacity: state.highlight_opacity
    })
  });
  if (!res.ok) {
    notify("Batch export failed.");
    return;
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "mockupforge-batch.zip";
  a.click();
  URL.revokeObjectURL(url);
  notify("Batch ZIP downloaded!");
};

init();
