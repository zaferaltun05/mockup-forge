// Shared by all views: translations, requests, uploads and the canvas with four draggable corners.

export const $ = (id) => document.getElementById(id);

// --- Translations ---------------------------------------------------------------------------------

const catalogs = {};
export const locale = { lang: "en" };

export async function loadCatalogs() {
  for (const lang of ["en", "tr"]) catalogs[lang] = await (await fetch(`/locales/${lang}.json`)).json();
}

export function t(key, values = {}) {
  const text = catalogs[locale.lang]?.[key] ?? catalogs.en?.[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, name) => values[name] ?? "");
}

export function translatePage() {
  document.documentElement.lang = locale.lang;
  document.title = `MockupForge — ${t("app.tagline")}`;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  for (const el of document.querySelectorAll("[data-i18n-label]")) el.setAttribute("aria-label", t(el.dataset.i18nLabel));
}

export const localName = (item) => (locale.lang === "tr" ? item.name_tr : item.name_en);

// --- Messages -------------------------------------------------------------------------------------

let toastTimer;
export function notify(text, isError = false) {
  const el = $("toast");
  el.textContent = text;
  el.classList.toggle("error", isError);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), isError ? 8000 : 4000);
}

export function notifyError(err) {
  notify(err instanceof ApiError ? err.message : t("error.offline"), true);
  if (!(err instanceof ApiError) && !(err instanceof TypeError)) console.error(err);
}

// --- Requests -------------------------------------------------------------------------------------

export class ApiError extends Error {
  constructor(code, detail) {
    const known = t(`error.${code}`);
    // "invalid_request" covers many cases, so the exact reason from the server is added.
    super(code === "invalid_request" ? `${known} ${detail}` : known);
    this.code = code;
  }
}

/** Largest picture and template file the server takes; filled in at the start. */
export const limits = { uploadBytes: Infinity, packBytes: Infinity };

/** Sends JSON, or a file as it is. Returns the response; throws ApiError with a translated message. */
export async function request(method, path, body) {
  const isFile = body instanceof Blob;
  if (isFile && body.size > (path === "/api/assets" ? limits.uploadBytes : limits.packBytes)) throw new ApiError("too_large");
  const res = await fetch(path, {
    method,
    headers: body === undefined ? {} : { "Content-Type": isFile ? "application/octet-stream" : "application/json" },
    body: body === undefined || isFile ? body : JSON.stringify(body)
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(data.error ?? "internal", data.message ?? "");
  }
  return res;
}

export async function saveResponse(res, name) {
  const url = URL.createObjectURL(await res.blob());
  saveUrl(url, name);
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function saveUrl(url, name) {
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
}

// --- Pictures -------------------------------------------------------------------------------------

/** A picture the user chose. It is uploaded once and afterwards referred to by its id. */
export class Picture {
  constructor(file) {
    this.file = file;
    this.name = file.name;
    this.id = null;
  }
  async upload() {
    if (!this.id) this.id = (await (await request("POST", "/api/assets", this.file)).json()).id;
    return this.id;
  }
}

/** Uploads what is missing and runs `send`. If the program was restarted, uploads everything again once. */
export async function withPictures(pictures, send) {
  for (const last of [false, true]) {
    for (const picture of pictures) await picture?.upload();
    try {
      return await send();
    } catch (err) {
      if (last || err.code !== "asset_missing") throw err;
      for (const picture of pictures) if (picture) picture.id = null;
    }
  }
}

export const loadImage = (src) =>
  new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new ApiError("bad_image"));
    img.src = src;
  });

// --- Canvas with four corners ---------------------------------------------------------------------

const clamp = (v) => Math.max(0, Math.min(1, v));

export function isConvex(quad) {
  return quad.every(([ax, ay], i) => {
    const [bx, by] = quad[(i + 1) % 4];
    const [cx, cy] = quad[(i + 2) % 4];
    return (bx - ax) * (cy - by) - (by - ay) * (cx - bx) > 0.0002;
  });
}

export class Stage {
  /** `paint(ctx, width, height)` draws the picture; `changed()` is called after a corner moved. */
  constructor(canvas, { paint, changed, clicked }) {
    Object.assign(this, { canvas, paint, changed, clicked, quad: null, showHandles: true, selected: 0, dragging: false });
    this.ctx = canvas.getContext("2d");
    canvas.addEventListener("pointerdown", (ev) => this.#down(ev));
    canvas.addEventListener("pointermove", (ev) => {
      if (this.dragging) this.#move(this.#position(ev));
    });
    for (const type of ["pointerup", "pointercancel"]) canvas.addEventListener(type, () => (this.dragging = false));
    canvas.addEventListener("keydown", (ev) => this.#key(ev));
    canvas.addEventListener("focus", () => this.draw());
    canvas.addEventListener("blur", () => this.draw());
  }

  resize(width, height) {
    if (this.canvas.width !== width) this.canvas.width = width;
    if (this.canvas.height !== height) this.canvas.height = height;
  }

  draw() {
    const { ctx, canvas, quad } = this;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    this.paint(ctx, canvas.width, canvas.height);
    if (!this.showHandles || !quad) return;
    // The canvas is shown smaller than it is on a phone; keep the corners large enough to touch.
    const unit = Math.max(1, canvas.width / (canvas.clientWidth || canvas.width));
    const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent");
    const points = quad.map(([x, y]) => [x * canvas.width, y * canvas.height]);
    ctx.strokeStyle = accent;
    ctx.lineWidth = 2 * unit;
    ctx.setLineDash([6 * unit, 4 * unit]);
    ctx.beginPath();
    points.forEach(([x, y]) => ctx.lineTo(x, y));
    ctx.closePath();
    ctx.stroke();
    ctx.setLineDash([]);
    points.forEach(([x, y], i) => {
      const active = document.activeElement === canvas && i === this.selected;
      ctx.beginPath();
      ctx.arc(x, y, (active ? 11 : 8) * unit, 0, Math.PI * 2);
      ctx.fillStyle = accent;
      ctx.fill();
      ctx.strokeStyle = "#ffffff";
      ctx.stroke();
    });
  }

  #position(ev) {
    const box = this.canvas.getBoundingClientRect();
    return [(ev.clientX - box.left) / box.width, (ev.clientY - box.top) / box.height];
  }

  #down(ev) {
    const [x, y] = this.#position(ev);
    const box = this.canvas.getBoundingClientRect();
    const distances = (this.showHandles && this.quad ? this.quad : []).map(([px, py]) =>
      Math.hypot((px - x) * box.width, (py - y) * box.height)
    );
    const nearest = distances.indexOf(Math.min(...distances));
    if (nearest >= 0 && distances[nearest] <= 22) {
      this.selected = nearest;
      this.dragging = true;
      this.canvas.setPointerCapture(ev.pointerId);
      this.draw();
    } else {
      this.clicked?.([clamp(x), clamp(y)]);
    }
  }

  #move([x, y]) {
    const next = this.quad.map((p, i) => (i === this.selected ? [clamp(x), clamp(y)] : p));
    if (!isConvex(next)) return; // Such a shape cannot be a flat surface
    this.quad = next;
    this.draw();
    this.changed();
  }

  #key(ev) {
    if (!this.quad || !this.showHandles) return;
    if (/^[1-4]$/.test(ev.key)) {
      this.selected = Number(ev.key) - 1;
      this.draw();
      return;
    }
    const step = ev.shiftKey ? 10 : 1;
    const moves = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
    if (!moves[ev.key]) return;
    ev.preventDefault();
    const [x, y] = this.quad[this.selected];
    this.#move([x + moves[ev.key][0] / this.canvas.width, y + moves[ev.key][1] / this.canvas.height]);
  }
}
