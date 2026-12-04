/* Media Transcriber — logica dell'interfaccia.
   Comunica con Python tramite window.pywebview.api (vedi gui_webview.py);
   Python invia gli eventi chiamando MT.emitMany([...]). */
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const icon = (id, cls = "ic") => `<svg class="${cls}"><use href="#${id}"/></svg>`;
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const reduceMQ = window.matchMedia("(prefers-reduced-motion: reduce)");
const state = {
  api: null, init: null, settings: {}, items: new Map(), order: [], selected: new Set(),
  anchor: null, shown: null, running: false, screen: "home", tab: "transcript",
  liveSegs: 0, logUnread: false, segs: [], view: "tempi",
};

/* ==========================================================================
   Onde sonore animate (canvas)
   ========================================================================== */
const Waves = (() => {
  const cv = $("#waves");
  const ctx = cv.getContext("2d");
  let w = 0, h = 0, dpr = 1, t = 0, last = 0, raf = 0, mode = "home", paused = false;
  const ribbons = {
    home: [
      { y: .52, amp: .10, k: 1.7, speed: .22, lines: 46, spread: 58, alpha: .30, phase: 0 },
      { y: .57, amp: .07, k: 2.4, speed: -.16, lines: 32, spread: 40, alpha: .20, phase: 2.1 },
      { y: .76, amp: .045, k: 1.2, speed: .12, lines: 22, spread: 46, alpha: .12, phase: 4.2 },
    ],
    workspace: [
      { y: 0, abs: 46, amp: 22, k: 1.5, speed: .16, lines: 26, spread: 24, alpha: .2, phase: 1 },
    ],
  };

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    w = cv.clientWidth; h = cv.clientHeight;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  function draw() {
    ctx.clearRect(0, 0, w, h);
    ctx.globalCompositeOperation = "lighter";
    const grad = ctx.createLinearGradient(0, 0, w, 0);
    grad.addColorStop(0, "rgb(40,123,255)");
    grad.addColorStop(.35, "rgb(34,211,238)");
    grad.addColorStop(.5, "rgb(40,123,255)");
    grad.addColorStop(.75, "rgb(60,110,255)");
    grad.addColorStop(1, "rgb(139,92,246)");
    ctx.strokeStyle = grad;
    ctx.lineWidth = 1;
    const step = Math.max(10, w / 140);
    for (const r of ribbons[mode]) {
      const base = r.abs != null ? r.abs : h * r.y;
      const amp = r.abs != null ? r.amp : h * r.amp;
      for (let i = 0; i < r.lines; i++) {
        const f = i / (r.lines - 1) - .5;
        ctx.globalAlpha = r.alpha * (1 - Math.abs(f) * 1.3);
        ctx.beginPath();
        for (let x = -step; x <= w + step; x += step) {
          const u = x / w;
          const env = .35 + .65 * Math.sin(Math.PI * Math.min(1, Math.max(0, u)));
          const y = base
            + amp * env * Math.sin(u * Math.PI * r.k + t * r.speed + r.phase + f * .5)
            + f * r.spread * (.55 + .45 * Math.sin(u * Math.PI * r.k * .7 - t * r.speed * .8 + r.phase));
          x <= -step ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;
  }

  function frame(now) {
    raf = requestAnimationFrame(frame);
    const fps = mode === "home" ? 30 : 18;
    if (now - last < 1000 / fps) return;
    const dt = Math.min(.1, (now - last) / 1000);
    last = now;
    t += dt;
    draw();
  }

  function sync() {
    cancelAnimationFrame(raf);
    const still = reduceMQ.matches || paused || document.hidden;
    if (still) draw(); else { last = performance.now(); raf = requestAnimationFrame(frame); }
  }

  window.addEventListener("resize", resize);
  document.addEventListener("visibilitychange", sync);
  reduceMQ.addEventListener?.("change", sync);
  resize(); sync();
  return {
    setMode(m) { mode = m; draw(); sync(); },
    pause(p) { paused = p; sync(); },
  };
})();

/* ==========================================================================
   Componente: menu a tendina
   ========================================================================== */
class Select {
  constructor(root, options, value, onChange) {
    this.root = root; this.options = options; this.value = value; this.onChange = onChange;
    const lead = root.dataset.icon ? icon(root.dataset.icon, "ic ic-lead") : "";
    root.innerHTML = `<button type="button" class="select-btn" aria-haspopup="listbox" aria-expanded="false">${lead}<span class="value"></span>${icon("i-chevron", "ic chev")}</button>`;
    this.btn = root.firstElementChild;
    this.menu = el("div", "select-menu");
    this.menu.setAttribute("role", "listbox");
    document.body.appendChild(this.menu);
    this.btn.addEventListener("click", e => { e.stopPropagation(); this.isOpen ? this.close() : this.open(); });
    this.btn.addEventListener("keydown", e => this.key(e));
    this.render();
  }
  get isOpen() { return this.root.classList.contains("open"); }
  render() {
    $(".value", this.btn).textContent = this.value ?? "";
    this.btn.title = this.value ?? "";
    this.menu.innerHTML = "";
    this.options.forEach((o, i) => {
      const it = el("div", "opt" + (o === this.value ? " selected" : ""), `<span>${esc(o)}</span>${icon("i-check")}`);
      it.setAttribute("role", "option");
      it.addEventListener("mousedown", e => { e.preventDefault(); this.pick(o); });
      it.addEventListener("mousemove", () => this.highlight(i));
      this.menu.appendChild(it);
    });
  }
  set(value) { this.value = value; this.render(); }
  pick(o) { this.close(); if (o !== this.value) { this.value = o; this.render(); this.onChange(o); } }
  highlight(i) { $$(".opt", this.menu).forEach((n, k) => n.classList.toggle("active", k === i)); this.hi = i; }
  open() {
    Select.closeAll();
    const r = this.btn.getBoundingClientRect();
    const below = window.innerHeight - r.bottom;
    this.menu.style.minWidth = r.width + "px";
    this.menu.style.left = r.left + "px";
    const up = below < 220 && r.top > below;
    this.menu.classList.toggle("up", up);
    this.menu.style.top = up ? "" : (r.bottom + 6) + "px";
    this.menu.style.bottom = up ? (window.innerHeight - r.top + 6) + "px" : "";
    this.root.classList.add("open");
    this.btn.setAttribute("aria-expanded", "true");
    this.menu.classList.add("show");
    const i = Math.max(0, this.options.indexOf(this.value));
    this.highlight(i);
    this.menu.children[i]?.scrollIntoView({ block: "nearest" });
  }
  close() { this.root.classList.remove("open"); this.btn.setAttribute("aria-expanded", "false"); this.menu.classList.remove("show"); }
  key(e) {
    const n = this.options.length;
    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault();
      if (!this.isOpen) return this.open();
      this.highlight(((this.hi ?? 0) + (e.key === "ArrowDown" ? 1 : n - 1)) % n);
      this.menu.children[this.hi]?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      this.isOpen ? this.pick(this.options[this.hi]) : this.open();
    } else if (e.key === "Escape") this.close();
  }
  static closeAll() { Select.all.forEach(s => s.close()); }
}
Select.all = [];
document.addEventListener("mousedown", e => { if (!e.target.closest(".select, .select-menu")) Select.closeAll(); });
window.addEventListener("resize", () => Select.closeAll());
document.addEventListener("scroll", () => Select.closeAll(), true);

/* ==========================================================================
   Utilità UI
   ========================================================================== */
let toastTimer = 0;
function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.toggle("err", err);
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
}

function setStatus(stateName, text, pct) {
  const s = $("#status");
  s.dataset.state = stateName;
  if (text != null) $("#status-text").textContent = text;
  $("#status-pct").textContent = pct != null ? `${Math.round(pct * 100)}%` : "";
  if (pct != null) $("#progress-fill").style.width = `${Math.max(0, Math.min(1, pct)) * 100}%`;
}

function showScreen(name) {
  if (state.screen === name) return;
  state.screen = name;
  document.body.classList.toggle("screen-home", name === "home");
  document.body.classList.toggle("screen-workspace", name === "workspace");
  Waves.setMode(name);
  if (name === "workspace") requestAnimationFrame(positionInk);
  else { const hz = $("#hero-drop"); hz.classList.remove("busy", "error"); resetHeroText(); }
}

function resetHeroText() {
  $$(".hero-title, .hero-sub").forEach(n => n.textContent = n.dataset.default);
}

/* ==========================================================================
   Coda
   ========================================================================== */
const STATUS_LABEL = { attesa: "In attesa", corso: "In corso", ok: "Completato", errore: "Errore", annullato: "Interrotto" };
const STATUS_ICON = { attesa: "i-clock", ok: "i-check-circle", errore: "i-alert", annullato: "i-stop" };

function renderQueue(list) {
  if (list) {
    state.order = list.map(i => i.id);
    state.items = new Map(list.map(i => [i.id, i]));
    for (const id of [...state.selected]) if (!state.items.has(id)) state.selected.delete(id);
  }
  const q = $("#queue");
  q.innerHTML = "";
  for (const id of state.order) q.appendChild(queueRow(state.items.get(id)));
  updateQueueMeta();
}

function queueRow(it) {
  const row = el("div", "q-item");
  row.dataset.id = it.id;
  row.dataset.kind = it.kind;
  row.dataset.status = it.status;
  row.setAttribute("role", "option");
  row.classList.toggle("selected", state.selected.has(it.id));
  fillRow(row, it);
  row.addEventListener("click", e => selectRow(it.id, e));
  row.addEventListener("dblclick", () => { state.shown = it.id; openResult("md"); });
  return row;
}

function fillRow(row, it) {
  const st = it.status === "corso"
    ? `<span class="spinner" style="width:14px;height:14px"></span>${Math.round((it.progress || 0) * 100)}%`
    : `${icon(STATUS_ICON[it.status])}${esc(it.status === "ok" ? it.info : STATUS_LABEL[it.status])}`;
  row.dataset.status = it.status;
  row.innerHTML = `<span class="q-ico">${icon(it.kind === "video" ? "i-play" : "i-music")}</span>
    <span style="min-width:0"><div class="q-name" title="${esc(it.path)}">${esc(it.name)}</div>
    <div class="q-sub">${esc(it.kind)} · ${esc(it.size)}${it.duration ? " · " + esc(it.duration) : ""}</div></span>
    <span class="q-state" title="${esc(it.error || STATUS_LABEL[it.status])}">${st}</span>
    <span class="q-bar"><i style="width:${(it.progress || 0) * 100}%"></i></span>`;
}

function updateRow(it) {
  state.items.set(it.id, it);
  const row = $(`.q-item[data-id="${it.id}"]`);
  if (row) fillRow(row, it); else renderQueue();
  updateQueueMeta();
}

function updateQueueMeta() {
  const all = state.order.map(id => state.items.get(id));
  const done = all.filter(i => i.status === "ok").length;
  $("#queue-count").textContent = `${all.length} file${done ? ` · ${done} completati` : ""}`;
  $(".card-queue").classList.toggle("has-items", all.length > 0);
  $$('[data-action="remove"], [data-action="clear"]').forEach(b => b.disabled = state.running || !all.length);
}

function selectRow(id, e) {
  if (e?.shiftKey && state.anchor != null) {
    const a = state.order.indexOf(state.anchor), b = state.order.indexOf(id);
    state.selected = new Set(state.order.slice(Math.min(a, b), Math.max(a, b) + 1));
  } else if (e?.ctrlKey) {
    state.selected.has(id) ? state.selected.delete(id) : state.selected.add(id);
    state.anchor = id;
  } else {
    state.selected = new Set([id]);
    state.anchor = id;
  }
  $$(".q-item").forEach(r => r.classList.toggle("selected", state.selected.has(+r.dataset.id)));
  const it = state.items.get(id);
  if (it && it.status !== "corso" && !e?.ctrlKey && !e?.shiftKey) showItem(id);
}

/* ==========================================================================
   Area risultato
   ========================================================================== */
function setMeta(text) { $("#meta").textContent = text; }

function clearTranscript() {
  $("#transcript").innerHTML = "";
  $(".card-main").classList.remove("has-result");
  state.liveSegs = 0;
  state.segs = [];
}

/* raggruppa i segmenti in paragrafi (a capo dopo pause > 2 s), come testo.txt */
function paragraphs(segs, gap = 2) {
  const out = [];
  let cur = [], prevEnd = null;
  for (const s of segs) {
    if (prevEnd != null && s.a - prevEnd > gap && cur.length) { out.push(cur.join(" ")); cur = []; }
    cur.push(s.text); prevEnd = s.b;
  }
  if (cur.length) out.push(cur.join(" "));
  return out;
}

function renderTranscript() {
  const box = $("#transcript");
  box.innerHTML = "";
  box.classList.toggle("plain", state.view === "testo");
  const frag = document.createDocumentFragment();
  if (state.view === "testo") paragraphs(state.segs).forEach(t => frag.appendChild(el("p", "para", esc(t))));
  else state.segs.forEach(s => frag.appendChild(segNode(s.ts, s.text, false)));
  box.appendChild(frag);
}

function setView(v) {
  state.view = v;
  $$(".segmented button").forEach(b => b.setAttribute("aria-checked", b.dataset.view === v));
  if (state.segs.length) renderTranscript();
  if (state.settings.vista !== v) { state.settings.vista = v; saveSettings(); }
}

function segNode(ts, text, animate = true) {
  const n = el("div", "seg");
  if (!animate) n.style.animation = "none";
  n.innerHTML = `<time>${esc(ts)}</time><p>${esc(text)}</p>`;
  return n;
}

function appendSegment(ev) {
  const box = $("#transcript");
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  $(".card-main").classList.add("has-result");
  const prev = state.segs[state.segs.length - 1];
  state.segs.push({ ts: ev.ts, text: ev.text, a: ev.a, b: ev.b });
  if (state.view === "testo") {
    box.classList.add("plain");
    const last = box.lastElementChild;
    if (last && last.classList.contains("para") && prev && ev.a - prev.b <= 2) last.textContent += " " + ev.text;
    else box.appendChild(el("p", "para", esc(ev.text)));
  } else box.appendChild(segNode(ev.ts, ev.text));
  state.liveSegs++;
  if (nearBottom) box.scrollTop = box.scrollHeight;
}

async function showItem(id) {
  state.shown = id;
  const it = state.items.get(id);
  if (!it) return;
  clearTranscript();
  if (it.status === "errore") {
    $(".card-main").classList.add("has-result");
    $("#transcript").innerHTML = `<div class="error-box"><b>Errore durante la trascrizione</b>${esc(it.error || "")}</div>`;
    setMeta(it.name);
    return;
  }
  if (it.status !== "ok") { setMeta(`${it.name} · ${STATUS_LABEL[it.status].toLowerCase()}`); return; }
  const r = await state.api.get_result(id);
  if (!r || state.shown !== id) return;
  setMeta(r.meta);
  const box = $("#transcript");
  state.segs = r.segments.map(([ts, text, a, b]) => ({ ts, text, a, b }));
  renderTranscript();
  if (!r.segments.length) box.appendChild(el("div", "note", esc(r.audio ? "Nessun parlato riconosciuto." : "Il file non contiene una traccia audio.")));
  box.scrollTop = 0;
  $(".card-main").classList.add("has-result");
  switchTab("transcript");
}

function switchTab(name) {
  state.tab = name;
  $$(".tab").forEach(t => { const on = t.dataset.tab === name; t.classList.toggle("active", on); t.setAttribute("aria-selected", on); });
  $("#panel-transcript").classList.toggle("active", name === "transcript");
  $("#panel-log").classList.toggle("active", name === "log");
  if (name === "log") { state.logUnread = false; $("#log-badge").hidden = true; }
  positionInk();
}

function positionInk() {
  const t = $(".tab.active");
  if (!t) return;
  const ink = $("#tab-ink");
  ink.style.left = t.offsetLeft + 10 + "px";
  ink.style.width = t.offsetWidth - 20 + "px";
}
window.addEventListener("resize", positionInk);

function addLog(ev) {
  const box = $("#log");
  const near = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
  const n = el("div", `log-line ${ev.tag || "dim"}`);
  n.innerHTML = `<time>${esc(ev.time)}</time><span>${esc(ev.text)}</span>`;
  box.appendChild(n);
  if (near) box.scrollTop = box.scrollHeight;
  if (ev.tag === "err" && state.tab !== "log") { state.logUnread = true; $("#log-badge").hidden = false; }
}

/* ==========================================================================
   Azioni
   ========================================================================== */
async function addFiles(kind) {
  if (state.screen === "home") heroBusy(true);
  const res = await (kind === "folder" ? state.api.add_folder_dialog() : state.api.add_files_dialog());
  if (state.screen === "home") heroBusy(false);
  afterAdd(res);
}

function heroBusy(on, text) {
  const hz = $("#hero-drop");
  hz.classList.toggle("busy", on);
  if (text) $(".hero-busy-text").textContent = text;
}

function afterAdd(res) {
  if (!res) return;
  renderQueue(res.items);
  if (res.added > 0) {
    if (state.screen === "home") setTimeout(() => showScreen("workspace"), 120);
    setStatus(state.running ? "busy" : "idle", `${res.added} file aggiunti alla coda.`);
    const firstNew = res.items[res.items.length - res.added];
    if (firstNew && !state.running) { state.selected = new Set([firstNew.id]); state.anchor = firstNew.id; renderQueue(); }
  } else if (res.ignored > 0) {
    const msg = "Nessun file audio o video supportato.";
    if (state.screen === "home") {
      const hz = $("#hero-drop");
      $(".hero-sub").textContent = msg;
      hz.classList.remove("error"); void hz.offsetWidth; hz.classList.add("error");
      setTimeout(resetHeroText, 3200);
    } else toast(msg, true);
  }
  if (res.ignored > 0 && res.added > 0) toast(`${res.ignored} file ignorati (formato non supportato)`, true);
}

async function removeSelected() {
  if (state.running || !state.selected.size) return;
  const res = await state.api.remove([...state.selected]);
  state.selected.clear();
  renderQueue(res.items);
  if (!res.items.length) goHomeIfEmpty();
  else if (state.shown && !state.items.has(state.shown)) { clearTranscript(); setMeta("Seleziona o trascrivi un file per vedere qui il risultato."); }
}

async function clearQueue() {
  if (state.running) return;
  const res = await state.api.clear();
  renderQueue(res.items);
  goHomeIfEmpty();
}

function goHomeIfEmpty() {
  if (state.order.length || state.running) return;
  clearTranscript();
  setMeta("Seleziona o trascrivi un file per vedere qui il risultato.");
  setStatus("idle", "Pronto. Aggiungi file audio o video alla coda.", 0);
  showScreen("home");
}

async function go() {
  if (state.running) {
    $("#go").disabled = true;
    setStatus("stop", "Interruzione in corso…");
    await state.api.stop();
    return;
  }
  if (!state.order.length) return addFiles("files");
  let res = await state.api.start(false);
  if (res && res.confirm) {
    if (!confirm(res.confirm)) return;
    res = await state.api.start(true);
  }
  if (res && res.error) { setStatus("error", res.error); toast(res.error, true); }
}

async function copyText() {
  const text = state.segs.length
    ? (state.view === "testo" ? paragraphs(state.segs).join("\n\n") : state.segs.map(s => `[${s.ts}] ${s.text}`).join("\n"))
    : "";
  if (!text) return toast("Niente da copiare: nessuna trascrizione visualizzata.", true);
  const ok = await state.api.copy_text(text);
  ok ? toast(state.view === "testo" ? "Testo unico copiato negli appunti" : "Trascrizione con tempi copiata negli appunti")
     : toast("Copia non riuscita", true);
}

async function openResult(kind) {
  if (state.shown == null) return toast("Seleziona prima un file completato.", true);
  const res = await state.api.open_result(state.shown, kind);
  if (res && res.error) toast(res.error, true);
}

async function chooseOut() {
  const res = await state.api.choose_output();
  if (res) { state.settings = res.settings; $("#dest-label").textContent = res.label; $("#dest-label").title = res.label; }
}

function toggleDrawer(open) {
  Select.closeAll();
  document.body.classList.toggle("drawer-open", open);
  $("#settings-drawer").setAttribute("aria-hidden", !open);
  $("#settings-open").setAttribute("aria-expanded", open);
  if (open) setTimeout(() => $("#settings-drawer .select-btn")?.focus(), 80);
  else $("#settings-open").focus();
}

function saveSettings() { state.api.save_settings(state.settings); }

const EMPTY = {
  idle: ["Nessuna trascrizione ancora", "Aggiungi un file alla coda e clicca su Trascrivi<br>per iniziare."],
  busy: ["Trascrizione in corso…", "Il testo comparirà qui man mano che viene riconosciuto."],
};
function setEmpty(kind) {
  $("#empty-title").textContent = EMPTY[kind][0];
  $("#empty-text").innerHTML = EMPTY[kind][1];
  $("#empty-state").classList.toggle("busy", kind === "busy");
}

function setRunning(on) {
  state.running = on;
  setEmpty(on ? "busy" : "idle");
  const b = $("#go");
  b.classList.toggle("running", on);
  b.disabled = false;
  $("#go-label").textContent = on ? "Interrompi" : "Trascrivi";
  Waves.pause(on);
  updateQueueMeta();
}

/* ==========================================================================
   Eventi da Python
   ========================================================================== */
window.MT = {
  emitMany(list) { for (const ev of list) MT.emit(ev); },
  emit(ev) {
    switch (ev.type) {
      case "queue": renderQueue(ev.items); break;
      case "item": updateRow(ev.item); break;
      case "added": if (state.screen === "home") heroBusy(false); afterAdd(ev); break;
      case "dropping": if (state.screen === "home") heroBusy(true, "Aggiunta dei file…"); break;
      case "running": setRunning(ev.value); break;
      case "start":
        state.shown = ev.id;
        clearTranscript();
        state.selected = new Set([ev.id]);
        $$(".q-item").forEach(r => r.classList.toggle("selected", +r.dataset.id === ev.id));
        $(`.q-item[data-id="${ev.id}"]`)?.scrollIntoView({ block: "nearest" });
        setMeta(`${ev.name} · trascrizione in corso…`);
        switchTab("transcript");
        break;
      case "progress": setStatus("busy", ev.text, ev.overall); break;
      case "segment": if (state.shown === ev.id) appendSegment(ev); break;
      case "result": if (state.shown === ev.id) setMeta(ev.meta); break;
      case "log": addLog(ev); break;
      case "status": setStatus(ev.state, ev.text, ev.pct); break;
    }
  },
};

/* ==========================================================================
   Avvio
   ========================================================================== */
function bindUI(init) {
  const s = state.settings;
  // badge dei formati nella home
  const audio = ["MP3", "M4A", "WAV", "OGG", "OPUS"], video = ["MP4", "MOV", "MKV", "WEBM"];
  $("#hero-badges").innerHTML = audio.map(f => `<span class="badge">${icon("i-music", "ic ic-audio")}${f}</span>`).join("")
    + video.map(f => `<span class="badge">${icon("i-play", "ic ic-video")}${f}</span>`).join("");

  $("#about-model").textContent = init.model_pill;
  $("#about-version").textContent = "Versione " + init.version;

  // menu a tendina
  const choices = { lingua: init.languages, modello: init.models.length ? init.models : ["Nessun modello trovato"],
    qualita: init.qualities, dispositivo: init.devices, fps: init.fps_choices };
  $$(".select[data-key]").forEach(root => {
    const key = root.dataset.key;
    const sel = new Select(root, choices[key], s[key], v => { s[key] = v; saveSettings(); });
    Select.all.push(sel);
  });
  // formati
  $$("#formats input").forEach(cb => {
    cb.checked = (s.formati || []).includes(cb.value);
    cb.addEventListener("change", () => {
      let f = $$("#formats input").filter(c => c.checked).map(c => c.value);
      if (!f.length) { cb.checked = true; f = [cb.value]; toast("Serve almeno un formato di esportazione", true); }
      s.formati = f; saveSettings();
    });
  });
  // toggle
  $$(".toggle input[data-key]").forEach(cb => {
    cb.checked = !!s[cb.dataset.key];
    cb.addEventListener("change", () => { s[cb.dataset.key] = cb.checked; saveSettings(); });
  });
  $("#dest-label").textContent = init.dest_label;
  $("#dest-label").title = init.dest_label;


  // pulsanti
  const actions = {
    "add-files": () => addFiles("files"), "add-folder": () => addFiles("folder"),
    remove: removeSelected, clear: clearQueue, "choose-out": chooseOut,
    copy: copyText, "open-md": () => openResult("md"), "open-dir": () => openResult("dir"), go,
    "open-settings": () => toggleDrawer(true), "close-settings": () => toggleDrawer(false),
  };
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-action]");
    if (b && !b.disabled && actions[b.dataset.action]) actions[b.dataset.action]();
  });
  $$(".tab").forEach(t => t.addEventListener("click", () => switchTab(t.dataset.tab)));
  $$(".segmented button").forEach(b => b.addEventListener("click", () => setView(b.dataset.view)));
  setView(s.vista === "testo" ? "testo" : "tempi");

  // aree di caricamento: click e tastiera
  for (const dz of [$("#hero-drop"), $("#side-drop")]) {
    dz.addEventListener("click", () => { if (!dz.classList.contains("busy")) addFiles("files"); });
    dz.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); addFiles("files"); } });
  }

  // drag & drop: evidenziazione (i percorsi completi li riceve Python)
  let depth = 0;
  const hasFiles = e => [...(e.dataTransfer?.types || [])].includes("Files");
  document.addEventListener("dragenter", e => { if (!hasFiles(e)) return; e.preventDefault(); depth++; document.body.classList.add("dragging"); });
  document.addEventListener("dragover", e => { if (!hasFiles(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = "copy"; });
  document.addEventListener("dragleave", e => { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) document.body.classList.remove("dragging"); });
  document.addEventListener("drop", e => { e.preventDefault(); depth = 0; document.body.classList.remove("dragging"); if (state.screen === "home") heroBusy(true, "Aggiunta dei file…"); });

  // tastiera
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && document.body.classList.contains("drawer-open") && !$(".select.open")) { toggleDrawer(false); return; }
    if (e.ctrlKey && e.key === ",") { e.preventDefault(); toggleDrawer(!document.body.classList.contains("drawer-open")); return; }
    if (document.body.classList.contains("drawer-open")) return;
    if (e.ctrlKey && e.key.toLowerCase() === "o") { e.preventDefault(); addFiles("files"); }
    else if (e.ctrlKey && e.key === "Enter") { e.preventDefault(); if (state.screen === "workspace") go(); }
    else if (e.key === "Delete" && state.screen === "workspace" && !e.target.closest("input")) removeSelected();
    else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && document.activeElement === $("#queue") && state.order.length) {
      e.preventDefault();
      const cur = state.order.indexOf(state.anchor);
      const nxt = Math.max(0, Math.min(state.order.length - 1, cur + (e.key === "ArrowDown" ? 1 : -1)));
      selectRow(state.order[nxt], { shiftKey: e.shiftKey });
      $(`.q-item[data-id="${state.order[nxt]}"]`)?.scrollIntoView({ block: "nearest" });
    }
  });
}

async function boot() {
  state.api = window.pywebview.api;
  const init = await state.api.init();
  state.init = init;
  state.settings = init.settings;
  if (init.reduced_motion) document.body.classList.add("reduced");
  bindUI(init);
  for (const ev of init.log) addLog(ev);
  renderQueue(init.items);
  if (init.items.length) showScreen("workspace");
  if (!init.models.length) setStatus("error", "Nessun modello Whisper trovato: vedi il Registro.");
  window.addEventListener("resize", () => Select.closeAll());
  await state.api.ui_ready();
}

if (window.pywebview && window.pywebview.api) boot();
else window.addEventListener("pywebviewready", boot, { once: true });
