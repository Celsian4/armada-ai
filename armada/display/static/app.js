// Armada display page: draws the scene the server sends and sends clicks back. No game logic lives here:
// legality, geometry and hidden information are all decided in Python. Every style value comes from the
// server's config (display.toml [page]); the only numbers below are 0/1 and index arithmetic.
"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";
const HUMAN = "human"; // the seat registry's reserved name: the browser answers for this seat
const STYLE_SEP = "@"; // a styled seat is named base@style
const NEUTRAL = "neutral"; // the default style, sent as the plain seat name
const ALL = "all"; // the "everything" view: the true game state
const MS_PER_SECOND = 1000; // unit conversion for the playback timer, not a setting
const OVERLAYS = ["bases", "zones", "arcs", "targeting"];

const S = {
  config: null, // options.config: [page] plus playback_speeds and follow_deciding_human
  options: null, // scenarios, rulesets, seats
  view: 0,
  scene: null,
  ghosts: [], // one per offered course of the pending course decision: {option_index, clicks, side, base}
  limits: null, // the pending course's {ship, speed, max_clicks, sides}, or null
  panel: null, // the maneuver tool a human is setting: {at, clicks, side}
  previews: new Map(), // course key -> /api/preview reply, for the scene shown (cleared by show())
  previewQueued: false, // a panel preview is waiting in the queue (it reads the panel when it runs)
  hover: null, // the course key of the hovered ghost, previewed instead of the panel's course
  serial: 0, // counts scenes shown, so a preview asked for an older one is dropped
  overlays: {},
  playing: false,
  timer: null,
  // the inline branch confirmation shown: {kind: "answer", option} | {kind: "spot", x, y} | {kind: "redecide"}
  confirm: null,
  highlight: new Set(), // ship and squadron uids highlighted by hovering a decision or a card
  followedCursor: null, // the cursor at which "view as" last followed a deciding human
  loadedRecord: null,
  queue: Promise.resolve(), // requests run one after another, in click order
};

// ---------- small helpers ----------

const $ = (id) => document.getElementById(id);

function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice("on".length), v);
    else if (v !== null && v !== undefined && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children) if (c !== null && c !== undefined) node.append(c);
  return node;
}

function svg(tag, attrs) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) node.setAttribute(k, v);
  return node;
}

const points = (poly) => poly.map((p) => p.join(",")).join(" ");
const polygon = (poly, attrs) => svg("polygon", { points: points(poly), ...attrs });
const playerColour = (owner) => S.config.player_colours[owner % S.config.player_colours.length];
const viewName = (v) => (v === ALL ? "everything" : `P${v}`);
const fmt = (value) => (typeof value === "string" ? value : JSON.stringify(value));

function setStatus(text, kind) {
  const s = $("status");
  s.textContent = text || "";
  s.className = kind || "";
}

// ---------- server ----------

async function api(path, body) {
  const init = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const res = await fetch(path, init);
  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    if (res.ok) throw new Error(`${path}: the reply is not JSON`);
  }
  if (!res.ok) throw new Error((data && data.error) || `${res.status} ${res.statusText}`);
  return data;
}

// Run ``fn`` after every earlier request has finished; errors land in the status line.
function enqueue(fn) {
  S.queue = S.queue.then(fn).catch((e) => {
    stopPlayback();
    setStatus(e.message, "error");
  });
  return S.queue;
}

// POST a scene-returning route with the current view, and draw the reply.
async function send(path, body) {
  const reply = await api(path, { ...(body || {}), view: S.view });
  setStatus("");
  await show(reply);
  return reply;
}

async function refresh() {
  await show(await api(`/api/state?view=${encodeURIComponent(S.view)}`));
}

async function show(reply) {
  S.scene = reply.scene;
  S.ghosts = reply.ghosts || [];
  S.limits = reply.limits || null;
  S.confirm = null; // a branch confirmation belongs to the position it was asked at
  S.serial += 1;
  S.previews = new Map();
  S.hover = null;
  if (await followDecidingHuman()) return;
  initPanel();
  render();
  if (S.panel) requestPreview();
}

// Hot seat: when a human seat is asked, "view as" switches to that player (once per position, so a manual
// switch afterwards sticks).
async function followDecidingHuman() {
  const sc = S.scene;
  const p = sc.pending;
  if (!S.config.follow_deciding_human || !p || p.type !== "decision") return false;
  if (sc.seats[p.player] !== HUMAN || S.followedCursor === sc.cursor) return false;
  S.followedCursor = sc.cursor;
  if (S.view === p.player) return false;
  S.view = p.player;
  await refresh();
  return true;
}

// ---------- actions ----------

const forward = () => enqueue(async () => {
  const before = S.scene;
  const reply = await send("/api/advance");
  if (unchanged(before, reply.scene)) explainStop(reply.scene);
});

// Moving the cursor by hand stops playback.
function back() {
  stopPlayback();
  enqueue(async () => {
    if (S.scene.cursor > 0) await send("/api/seek", { to: S.scene.cursor - 1 });
  });
}

function seek(to) {
  stopPlayback();
  enqueue(() => send("/api/seek", { to }));
}

function setView(v) {
  S.view = v;
  enqueue(refresh);
}

function chooseOption(index) {
  const sc = S.scene;
  if (sc.cursor < sc.length && sc.recorded_option !== index) {
    S.confirm = { kind: "answer", option: index };
    renderDecision();
    return;
  }
  enqueue(() => send("/api/answer", { option: index }));
}

// A spot typed by hand: the server takes it or says why not (the message lands in the status line).
function chooseSpot(ev) {
  ev.preventDefault();
  const sc = S.scene;
  const [x, y] = ["spot-x", "spot-y"].map((id) => $(id).valueAsNumber);
  if (sc.cursor < sc.length) {
    S.confirm = { kind: "spot", x, y };
    renderDecision();
    return;
  }
  enqueue(() => send("/api/spot", { x, y }));
}

function askRedecide() {
  S.confirm = { kind: "redecide" };
  renderDecision();
}

function confirmBranch() {
  const c = S.confirm;
  S.confirm = null;
  if (c.kind === "answer") enqueue(() => send("/api/answer", { option: c.option }));
  else if (c.kind === "spot") enqueue(() => send("/api/spot", { x: c.x, y: c.y }));
  else if (c.kind === "course") enqueue(() => send("/api/course", { clicks: c.clicks, side: c.side }));
  else enqueue(() => send("/api/redecide"));
}

function cancelBranch() {
  S.confirm = null;
  renderDecision();
}

function newGame(ev) {
  ev.preventDefault();
  stopPlayback();
  enqueue(async () => {
    S.followedCursor = null;
    S.confirm = null;
    S.panel = null;
    await send("/api/new", {
      scenario: $("new-scenario").value, ruleset: $("new-ruleset").value,
      seed: Number($("new-seed").value), seats: chosenSeats(), features: chosenFeatures(),
    });
  });
}

// One checkbox per feature the chosen ruleset declares, checked by its default. Only boxes that differ from the
// default are sent, so a scenario's pins still apply to the rest.
function buildFeatureBoxes() {
  const declared = S.options.features[$("new-ruleset").value] || [];
  $("feature-boxes").replaceChildren(...declared.map((f) => el("label", { title: f.description },
    el("input", { id: `feature-${f.name}`, type: "checkbox", checked: f.default, "data-default": String(f.default) }),
    ` ${f.title}`)));
}

function chosenFeatures() {
  const out = {};
  for (const box of document.querySelectorAll("#feature-boxes input")) {
    if (String(box.checked) !== box.dataset.default) out[box.id.slice("feature-".length)] = box.checked;
  }
  return out;
}

function chosenSeats() {
  return [...document.querySelectorAll("#seat-pickers select[id^=seat-]")].map((seat) => {
    const style = $(`style-${seat.id.slice("seat-".length)}`).value;
    return style && style !== NEUTRAL ? `${seat.value}${STYLE_SEP}${style}` : seat.value;
  });
}

async function pickRecordFile() {
  const file = $("load-file").files[0];
  S.loadedRecord = null;
  $("load-go").disabled = true;
  $("load-name").textContent = "";
  if (!file) return;
  try {
    const record = JSON.parse(await file.text());
    S.loadedRecord = record;
    $("load-name").textContent = `${record.scenario}, seed ${record.seed}, ${(record.answers || []).length} steps`;
    if (Array.isArray(record.seats)) buildSeatPickers(record.seats);
    if (record.scenario) $("new-scenario").value = record.scenario;
    if (record.ruleset_id) $("new-ruleset").value = record.ruleset_id;
    if (record.seed !== undefined) $("new-seed").value = record.seed;
    $("load-go").disabled = false;
  } catch (e) {
    setStatus(`not a record: ${e.message}`, "error");
  }
}

function loadRecord() {
  if (!S.loadedRecord) return;
  stopPlayback();
  const record = S.loadedRecord;
  enqueue(async () => {
    S.followedCursor = null;
    S.confirm = null;
    S.panel = null;
    await send("/api/load", { record, seats: chosenSeats() });
  });
}

function saveRecord() {
  enqueue(async () => {
    const record = await api("/api/record");
    const blob = new Blob([JSON.stringify(record)], { type: "application/json" });
    const a = el("a", { href: URL.createObjectURL(blob), download: `${record.scenario}-seed${record.seed}-${record.answers.length}.json` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 0); // after the browser has started the download
  });
}

// ---------- courses: the maneuver tool ----------

const courseKey = (clicks, side) => JSON.stringify([clicks, side]);

// A human seat's course decision whose options this view is sent: the page shows the maneuver tool panel.
function humanCourse() {
  const sc = S.scene;
  const p = sc.pending;
  return Boolean(p && p.type === "decision" && p.is_course && p.options !== null && S.limits
    && sc.seats[p.player] === HUMAN);
}

// Start the panel on a course the engine offers (the recorded one inside the timeline, else straight ahead,
// else the first), so Confirm works at once. It is kept while the position stays the same (a view switch).
function initPanel() {
  if (!humanCourse()) {
    S.panel = null;
    return;
  }
  const sc = S.scene;
  const at = `${sc.cursor}/${sc.length}/${S.limits.ship}`;
  const fits = S.panel && S.panel.clicks.length === S.limits.speed
    && S.panel.clicks.every((c, j) => Math.abs(c) <= S.limits.max_clicks[j]);
  if (S.panel && S.panel.at === at && fits) return;
  const straight = S.ghosts.find((g) => g.clicks.every((c) => c === 0));
  const recorded = S.ghosts.find((g) => g.option_index === sc.recorded_option);
  const start = recorded || straight || S.ghosts[0];
  S.panel = { at, clicks: [...start.clicks], side: start.side };
}

function setPanel(clicks, side) {
  S.panel = { ...S.panel, clicks: [...clicks], side };
  if (S.confirm && S.confirm.kind === "course") S.confirm = null;
  renderDecision();
  drawGhosts();
  drawTool();
  requestPreview();
}

function stepJoint(joint, by) {
  const clicks = [...S.panel.clicks];
  clicks[joint] += by;
  setPanel(clicks, S.panel.side);
}

// The /api/preview reply for a course at the scene shown, cached per course; null if the scene changed while
// asking. Each reply is filed under its own course, so an older reply never stands in for a newer panel state.
async function fetchPreview(clicks, side) {
  const key = courseKey(clicks, side);
  if (S.previews.has(key)) return S.previews.get(key);
  const serial = S.serial;
  const reply = await api("/api/preview", { clicks, side });
  if (serial !== S.serial) return null;
  S.previews.set(key, reply);
  return reply;
}

// Preview the panel's course through the request queue; changes made while one waits share it.
function requestPreview() {
  if (S.previewQueued) return;
  S.previewQueued = true;
  enqueue(async () => {
    S.previewQueued = false;
    if (!S.panel) return;
    await fetchPreview(S.panel.clicks, S.panel.side);
    if (!S.panel) return;
    renderDecision();
    drawTool();
  });
}

const panelPreview = () => (S.panel ? S.previews.get(courseKey(S.panel.clicks, S.panel.side)) || null : null);

function hoverGhost(g) {
  const key = courseKey(g.clicks, g.side);
  S.hover = key;
  enqueue(async () => {
    if (S.hover !== key) return;
    await fetchPreview(g.clicks, g.side);
    if (S.hover === key) drawTool();
  });
}

function unhoverGhost() {
  S.hover = null;
  drawTool();
}

function confirmCourse() {
  const r = panelPreview();
  if (!r || !r.legal) return;
  const { clicks, side } = S.panel;
  const sc = S.scene;
  if (sc.cursor < sc.length && sc.recorded_option !== r.option_index) {
    S.confirm = { kind: "course", clicks, side };
    renderDecision();
    return;
  }
  enqueue(() => send("/api/course", { clicks, side }));
}

// ---------- playback ----------

const unchanged = (a, b) => a && b && a.cursor === b.cursor && a.length === b.length;

function explainStop(sc) {
  if (sc.game_over) setStatus("Game over.");
  else if (sc.waiting_for_human) setStatus(`Waiting for P${sc.pending.player} (human) to decide.`, "warning");
  else setStatus("Nothing to advance.");
}

function startPlayback() {
  S.playing = true;
  renderPlayButton();
  schedule();
}

function stopPlayback() {
  S.playing = false;
  clearTimeout(S.timer);
  S.timer = null;
  renderPlayButton();
}

function schedule() {
  const speed = Number($("speed").value);
  S.timer = setTimeout(tick, MS_PER_SECOND / speed);
}

function tick() {
  enqueue(async () => {
    if (!S.playing) return;
    const before = S.scene;
    const reply = await send("/api/advance");
    const sc = reply.scene;
    if (sc.waiting_for_human || sc.game_over || unchanged(before, sc)) {
      stopPlayback();
      explainStop(sc);
    } else if (S.playing) {
      schedule();
    }
  });
}

// ---------- drawing: the table ----------

function render() {
  S.highlight = new Set(); // the hovered element is redrawn, so its mouseleave never comes
  renderTable();
  renderBanner();
  renderSummary();
  renderDecision();
  renderShips();
  renderSquadrons();
  renderEvents();
  renderBar();
}

function renderTable() {
  const sc = S.scene;
  const { width, depth } = sc.play_area;
  const table = $("table");
  table.setAttribute("viewBox", `0 0 ${width} ${depth}`);
  $("world").setAttribute("transform", `translate(0 ${depth}) scale(1 -1)`);
  const clip = $("play-clip-rect");
  clip.setAttribute("width", width);
  clip.setAttribute("height", depth);
  drawArea(sc);
  drawObstacles(sc);
  drawShips(sc);
  drawSquadrons(sc);
  drawTrace(sc);
  drawGhosts();
  drawTool();
  applyOverlays();
  applyHighlight();
}

function clear(id) {
  const g = $(id);
  g.replaceChildren();
  return g;
}

function drawArea(sc) {
  const c = S.config;
  clear("layer-area").append(svg("rect", {
    x: 0, y: 0, width: sc.play_area.width, height: sc.play_area.depth, fill: c.play_area_colour,
    stroke: c.zone_colour, "stroke-width": c.stroke_widths.area,
  }));
}

// Text in the flipped world frame: counter-flip it about its own anchor so it reads upright.
function label(x, y, text, attrs) {
  const t = svg("text", {
    transform: `translate(${x} ${y}) scale(1 -1)`, "font-size": S.config.label_font_size,
    fill: S.config.label_colour, "text-anchor": "middle", "dominant-baseline": "middle", ...attrs,
  });
  t.textContent = text;
  return t;
}

function drawObstacles(sc) {
  const c = S.config;
  const g = clear("layer-obstacles");
  const style = {
    fill: c.obstacle_colour, "fill-opacity": c.obstacle_fill_opacity, stroke: c.obstacle_colour,
    "stroke-width": c.stroke_widths.obstacle,
  };
  for (const o of sc.obstacles) {
    const og = svg("g", { "data-testid": "obstacle", "data-name": o.name });
    if (o.circle) {
      const [[cx, cy], r] = o.circle;
      og.append(svg("circle", { cx, cy, r, ...style }));
      og.append(label(cx, cy, o.name, { fill: c.label_colour }));
    } else {
      for (const piece of o.pieces) og.append(polygon(piece, style));
    }
    g.append(og);
  }
}

function drawShips(sc) {
  const c = S.config;
  const g = clear("layer-ships");
  for (const ship of sc.ships) {
    const colour = playerColour(ship.owner);
    const sg = svg("g", {
      "data-testid": "ship", "data-uid": ship.uid, class: "ship",
      opacity: ship.destroyed ? c.destroyed_opacity : null,
    });
    const arcs = svg("g", { class: "ov-arcs", "clip-path": "url(#play-clip)" });
    for (const [, poly] of ship.arcs) {
      arcs.append(polygon(poly, {
        fill: colour, "fill-opacity": c.arc_opacity, stroke: colour, "stroke-width": c.stroke_widths.arc,
      }));
    }
    const zones = svg("g", { class: "ov-zones" });
    for (const [, poly] of ship.zones) {
      zones.append(polygon(poly, { fill: "none", stroke: c.zone_colour, "stroke-width": c.stroke_widths.zone }));
    }
    const base = svg("g", { class: "ov-bases" });
    base.append(polygon(ship.base, {
      class: "base", fill: colour, "fill-opacity": c.ship_fill_opacity, stroke: colour,
      "stroke-width": c.stroke_widths.base,
    }));
    const bow = ship.zones.find(([zone]) => zone === "front");
    if (bow) base.append(polygon(bow[1], { fill: colour, "fill-opacity": c.bow_opacity, stroke: "none" }));
    const targeting = svg("g", { class: "ov-targeting" });
    for (const [, [x, y]] of ship.targeting) {
      targeting.append(svg("circle", { cx: x, cy: y, r: c.targeting_radius, fill: c.zone_colour }));
    }
    const [x, y] = ship.pose;
    sg.append(arcs, zones, base, targeting, label(x, y, `${ship.name} #${ship.uid}`));
    g.append(sg);
  }
}

// Squadrons, in a game that has any: round bases with their number; the list beside the table says the rest.
function drawSquadrons(sc) {
  const c = S.config;
  const g = clear("layer-squadrons");
  for (const s of sc.squadrons || []) {
    const colour = playerColour(s.owner);
    const [cx, cy] = s.centre;
    const sg = svg("g", {
      "data-testid": "squadron", "data-uid": s.uid, class: "squadron",
      opacity: s.destroyed ? c.destroyed_opacity : null,
    });
    const base = svg("g", { class: "ov-bases" });
    base.append(svg("circle", {
      class: "base", cx, cy, r: s.radius, fill: colour, "fill-opacity": c.ship_fill_opacity, stroke: colour,
      "stroke-width": c.stroke_widths.base,
    }));
    const title = svg("title", {});
    title.textContent = `${s.title}, hull ${s.hull} of ${s.max_hull}`;
    sg.append(title, base, label(cx, cy, `#${s.uid}`));
    g.append(sg);
  }
}

// The last move: where the ship started, the tool as set, where the tool put it and where the engine left it
// (drawn in the "actual" colour only when it differs from the planned end).
function drawTrace(sc) {
  const c = S.config;
  const g = clear("layer-trace");
  const t = sc.trace;
  if (!t) return;
  const line = (width, colour) => ({ fill: "none", stroke: colour || c.trace_colour, "stroke-width": width });
  g.append(polygon(t.start, { "data-testid": "trace-start", ...line(c.stroke_widths.trace), "stroke-dasharray": c.trace_dash }));
  for (const rect of t.tool) g.append(polygon(rect, { "data-testid": "trace-tool", ...line(c.stroke_widths.tool) }));
  g.append(polygon(t.planned, { "data-testid": "trace-planned", ...line(c.stroke_widths.trace) }));
  if (t.differs) {
    g.append(polygon(t.actual, { "data-testid": "trace-actual", ...line(c.stroke_widths.actual, c.trace_actual_colour) }));
  }
}

// One ghost per offered course, whoever decides. Hovering previews it; for a human, a click picks it.
function drawGhosts() {
  const c = S.config;
  const g = clear("layer-ghosts");
  const chosen = S.panel ? courseKey(S.panel.clicks, S.panel.side) : null;
  const pick = humanCourse();
  for (const ghost of S.ghosts) {
    const selected = courseKey(ghost.clicks, ghost.side) === chosen;
    g.append(polygon(ghost.base, {
      "data-testid": "ghost", "data-option": ghost.option_index, class: pick ? "ghost pick" : "ghost",
      fill: c.ghost_colour, "fill-opacity": c.ghost_opacity, stroke: c.ghost_colour,
      "stroke-width": selected ? c.stroke_widths.ghost_selected : c.stroke_widths.ghost,
    }));
    const node = g.lastChild;
    node.addEventListener("mouseenter", () => hoverGhost(ghost));
    node.addEventListener("mouseleave", unhoverGhost);
    if (pick) node.addEventListener("click", () => setPanel(ghost.clicks, ghost.side));
    node.append(svg("title", {}));
    node.lastChild.textContent = `${JSON.stringify(ghost.clicks)} ${ghost.side}`;
  }
  drawSpots(g);
}

// The spots suggested to a squadron that is asked where it goes, drawn like the ghosts of courses; for a human, a
// click on one answers with it, as its button does.
function drawSpots(g) {
  const c = S.config;
  const sc = S.scene;
  if (!sc.spot) return;
  const radius = sc.squadrons.find((s) => s.uid === sc.spot.squadron).radius;
  const pick = sc.seats[sc.pending.player] === HUMAN;
  for (const [option, [cx, cy]] of sc.spot.suggested) {
    const node = svg("circle", {
      "data-testid": "spot", "data-option": option, class: pick ? "spot pick" : "spot", cx, cy, r: radius,
      fill: c.ghost_colour, "fill-opacity": c.ghost_opacity, stroke: c.ghost_colour,
      "stroke-width": c.stroke_widths.ghost,
    });
    if (pick) node.addEventListener("click", () => chooseOption(option));
    g.append(node);
  }
}

// The suggested spot of the option hovered (none for null) is outlined like a chosen ghost.
function markSpot(option) {
  const { ghost, ghost_selected } = S.config.stroke_widths;
  for (const node of document.querySelectorAll("#layer-ghosts .spot")) {
    node.setAttribute("stroke-width", node.dataset.option === String(option) ? ghost_selected : ghost);
  }
}

// The course hovered, else the one the panel is set to: the tool, the planned end and the engine's actual end.
function drawTool() {
  const c = S.config;
  const g = clear("layer-tool");
  const r = (S.hover && S.previews.get(S.hover)) || panelPreview();
  if (!r) return;
  for (const rect of r.tool) {
    g.append(polygon(rect, {
      "data-testid": "tool-rect", fill: c.tool_colour, "fill-opacity": c.tool_fill_opacity, stroke: c.tool_colour,
      "stroke-width": c.stroke_widths.tool,
    }));
  }
  const outline = (colour, width) => ({ fill: "none", stroke: colour, "stroke-width": width });
  if (r.planned) g.append(polygon(r.planned, { "data-testid": "tool-planned", ...outline(c.planned_colour, c.stroke_widths.planned) }));
  if (r.actual) {
    g.append(polygon(r.actual.base, {
      "data-testid": "tool-actual",
      ...(r.differs ? outline(c.trace_actual_colour, c.stroke_widths.actual) : outline(c.planned_colour, c.stroke_widths.planned)),
    }));
  }
}

function applyOverlays() {
  const table = $("table");
  for (const name of OVERLAYS) table.classList.toggle(`hide-${name}`, !S.overlays[name]);
}

function setHighlight(uids) {
  S.highlight = new Set(uids);
  applyHighlight();
}

function applyHighlight() {
  const c = S.config;
  const units = [...S.scene.ships, ...(S.scene.squadrons || [])];
  for (const sg of document.querySelectorAll("#layer-ships g.ship, #layer-squadrons g.squadron")) {
    const on = S.highlight.has(Number(sg.dataset.uid));
    const base = sg.querySelector(".base");
    const unit = units.find((s) => String(s.uid) === sg.dataset.uid);
    base.setAttribute("stroke", on ? c.highlight_colour : playerColour(unit.owner));
    base.setAttribute("stroke-width", on ? c.stroke_widths.highlight : c.stroke_widths.base);
    sg.classList.toggle("highlight", on);
  }
  for (const card of document.querySelectorAll(".ship-card")) {
    card.classList.toggle("highlight", S.highlight.has(Number(card.dataset.uid)));
  }
}

// Ship and squadron uids named in a decision's context, under the keys the config lists as naming one.
function contextShips(pending) {
  const keys = new Set(S.config.ship_context_keys);
  return (pending.context || []).filter(([k, v]) => keys.has(k) && Number.isInteger(v)).map(([, v]) => v);
}

// ---------- drawing: panels ----------

const HELP_KEY = "armada-display-help-dismissed";

function helpDismissed() {
  try { return localStorage.getItem(HELP_KEY) === "1"; } catch (e) { return false; }
}

function setHelp(open, remember) {
  $("help").hidden = !open;
  $("help-toggle").setAttribute("aria-expanded", String(open));
  if (remember) {
    try { localStorage.setItem(HELP_KEY, open ? "0" : "1"); } catch (e) { /* storage unavailable */ }
  }
}

// What happens next, as (text, ui colour key, state name).
function bannerState(sc) {
  const p = sc.pending;
  if (sc.game_over) {
    const r = sc.result;
    const text = !r ? "Game over" : r.winner === null ? "Game over: draw" : `Game over: P${r.winner} wins by ${r.margin}`;
    return [text, "over_turn", "over"];
  }
  if (sc.cursor < sc.length) {
    return [`Replaying step ${sc.cursor} of ${sc.length}: press > to continue`, "replay_turn", "replay"];
  }
  if (sc.waiting_for_human) {
    return [`Your turn (P${p.player}): choose in the Decision box below`, "your_turn", "human"];
  }
  if (p && p.type === "decision" && sc.seats[p.player] === HUMAN) {
    return [`Forced move for you (P${p.player}): press >`, "your_turn", "forced"];
  }
  if (p && p.type === "decision") {
    return [`Bot's turn (P${p.player}, ${sc.seats[p.player]}): press > to step or Play to run`, "bot_turn", "bot"];
  }
  if (p) return ["Chance next: press > to resolve it", "bot_turn", "chance"];
  return ["Nothing pending", "bot_turn", "idle"];
}

function renderBanner() {
  const sc = S.scene;
  const [text, colour, state] = bannerState(sc);
  const box = $("banner");
  box.textContent = text;
  box.dataset.state = state;
  box.style.setProperty("--banner-colour", `var(--ui-${colour})`);
  $("decision").classList.toggle("your-turn", state === "human");
}

function renderSummary() {
  const sc = S.scene;
  const box = $("summary");
  const scores = sc.players.map((p) => `P${p.index} ${p.score}`).join(" · ");
  const seats = sc.seats.map((name, i) => el("span", { class: "chip", style: `border-color:${playerColour(i)}`, text: `P${i}: ${name}` }));
  const viewing = el("div", { class: sc.view === ALL ? "view-all" : "muted", text:
    sc.view === ALL ? "Viewing EVERYTHING (true state, hidden information shown)" : `Viewing as P${sc.view}` });
  const lines = [
    el("h2", { text: `Round ${sc.round} · ${sc.phase}` }),
    el("div", { text: `first player P${sc.first_player}${sc.turn_player === null ? "" : ` · turn P${sc.turn_player}`}` }),
    el("div", { text: `scores ${scores}` }),
    el("div", {}, ...seats),
    viewing,
  ];
  if (sc.trace) {
    lines.push(el("div", { id: "trace-note", class: sc.trace.differs ? "trace-differs" : "muted", text: sc.trace.differs
      ? `Last move (#${sc.trace.ship}): the engine left the ship away from the tool's end (red outline).`
      : `Last move (#${sc.trace.ship}): ended where the tool put it.` }));
  }
  if (sc.game_over && sc.result) {
    const r = sc.result;
    lines.push(el("div", { class: "result", text:
      `Game over: ${r.winner === null ? "draw" : `P${r.winner} wins`} (${r.scores.join(" – ")}, margin ${r.margin})` }));
  }
  box.replaceChildren(...lines);
}

// The one place that shows the pending decision: option buttons, or the maneuver tool for a human's course.
function renderDecision() {
  const sc = S.scene;
  const box = $("decision");
  const p = sc.pending;
  const parts = [el("h3", { text: "Decision" })];
  if (!p) {
    parts.push(el("div", { class: "muted", text: sc.game_over ? "The game is over." : "Nothing pending." }));
  } else if (p.type === "chance") {
    parts.push(el("div", { text: `Chance: ${p.kind} (forward resolves it)` }));
  } else {
    const seat = sc.seats[p.player];
    parts.push(el("div", { class: "prompt", text: `P${p.player} (${seat}) · ${p.kind}: ${p.prompt}` }));
    if (p.context.length) {
      parts.push(el("div", { class: "muted", text: p.context.map(([k, v]) => `${k}=${fmt(v)}`).join(" · ") }));
    }
    if (p.options !== null && seat !== HUMAN) {
      parts.push(el("div", { class: "muted", id: "override-note", text: "Override: choose for the bot" }));
    }
    if (p.options === null) {
      parts.push(el("div", { class: "muted", text: `Hidden from ${viewName(sc.view)}.` }));
    } else if (humanCourse() && S.panel) {
      parts.push(renderCoursePanel());
    } else {
      parts.push(renderOptions(p));
      if (sc.spot) parts.push(renderSpotForm());
    }
    if (sc.cursor < sc.length && seat !== HUMAN) {
      parts.push(el("button", { id: "redecide", type: "button", onclick: askRedecide, text: "Re-decide here (ask the bot again)" }));
    }
    if (S.confirm) parts.push(renderConfirm());
  }
  box.replaceChildren(...parts);
}

function renderOptions(p) {
  const sc = S.scene;
  const ships = contextShips(p);
  const list = el("div", { class: "options" });
  for (const o of p.options) {
    const recorded = sc.recorded_option === o.index;
    list.append(el("button", {
      type: "button", "data-option": o.index, class: recorded ? "recorded" : null,
      title: recorded ? "the answer recorded here" : null,
      onclick: () => chooseOption(o.index),
      onmouseenter: () => hoverOption(o.index, ships), onmouseleave: unhoverOption,
      text: recorded ? `${o.label} (recorded)` : o.label,
    }));
  }
  return list;
}

// Any other spot for the squadron, typed: the middle of its base, in millimetres on the table.
function renderSpotForm() {
  const field = (id, text) => el("label", {}, `${text} `,
    el("input", { id, type: "number", step: "any", required: true }));
  return el("form", { id: "spot-form", onsubmit: chooseSpot },
    el("span", { class: "muted", text: "or any other spot (mm):" }), field("spot-x", "x"), field("spot-y", "y"),
    el("button", { id: "spot-go", type: "submit", text: "Put it there" }));
}

// Hovering an option highlights the ships it names and, for a course or a spot, shows it on the table.
function hoverOption(index, ships) {
  setHighlight(ships);
  const ghost = S.ghosts.find((g) => g.option_index === index);
  if (ghost) hoverGhost(ghost);
  markSpot(index);
}

function unhoverOption() {
  setHighlight([]);
  markSpot(null);
  if (S.hover) unhoverGhost();
}

// One row per joint (- value +, within the speed chart; positive clicks turn left), the tool's side, the
// engine's verdict, Confirm.
function renderCoursePanel() {
  const L = S.limits;
  const P = S.panel;
  const r = panelPreview();
  const rows = L.max_clicks.map((most, j) => el("div", { class: "joint" },
    el("span", { class: "k", text: `joint ${j + 1}` }),
    el("button", { id: `joint-${j}-minus`, type: "button", title: "turn right", disabled: P.clicks[j] <= -most,
      onclick: () => stepJoint(j, -1), text: "−" }),
    el("span", { id: `joint-${j}-value`, class: "value", text: String(P.clicks[j]) }),
    el("button", { id: `joint-${j}-plus`, type: "button", title: "turn left", disabled: P.clicks[j] >= most,
      onclick: () => stepJoint(j, 1), text: "+" }),
    el("span", { class: "muted", text: `of ±${most}` })));
  const sides = L.sides.length ? el("div", { class: "joint" }, el("span", { class: "k", text: "tool side" }),
    ...L.sides.map((side) => el("button", {
      id: `side-${side}`, type: "button", "aria-pressed": String(P.side === side),
      onclick: () => setPanel(P.clicks, side), text: side,
    }))) : null;
  let note = null;
  if (!r) note = el("div", { class: "muted", text: "checking with the engine…" });
  else if (r.actual && r.actual.destroyed) note = el("div", { class: "trace-differs", text: "The engine destroys the ship on this course." });
  else if (r.actual && r.differs) {
    note = el("div", { class: "trace-differs", text: "The engine stops the ship short of the tool's end (red outline)." });
  }
  return el("div", { id: "course-panel" },
    el("div", { class: "muted", text: `speed ${L.speed} · + turns left · click a ghost to take its course` }),
    ...rows, sides,
    el("div", { id: "course-reason", class: "reason", text: r && !r.legal ? r.reason : "" }),
    note,
    el("button", { id: "course-confirm", type: "button", disabled: !(r && r.legal), onclick: confirmCourse, text: "Confirm course" }));
}

function renderConfirm() {
  const sc = S.scene;
  const n = sc.length - sc.cursor;
  const steps = `${n} later step${n === 1 ? "" : "s"}`;
  const text = {
    redecide: `If the bot answers differently, this discards ${steps}.`,
    spot: `If this is another spot than the recorded one, this discards ${steps}.`,
  }[S.confirm.kind] || `This discards ${steps}.`;
  return el("div", { id: "branch-confirm", class: "confirm" },
    el("span", { text }),
    el("button", { id: "branch-ok", type: "button", onclick: confirmBranch, text: "Continue" }),
    el("button", { id: "branch-cancel", type: "button", onclick: cancelBranch, text: "Cancel" }));
}

function renderShips() {
  const sc = S.scene;
  const cards = sc.ships.map((s) => {
    const flags = [s.destroyed ? "destroyed" : null, s.activated ? "activated" : null].filter(Boolean).join(", ");
    const dials = s.dials === null ? `${s.dial_count} hidden` : (s.dials.length ? s.dials.join(", ") : "none");
    const damage = [s.faceup.length ? `face up: ${s.faceup.join(", ")}` : null,
      `face down: ${s.facedown_count}`, s.facedown ? `(${s.facedown.join(", ") || "none"})` : null]
      .filter(Boolean).join(" ");
    const row = (k, v) => el("div", { class: "row" }, el("span", { class: "k", text: k }), el("span", { text: v }));
    return el("div", {
      class: "ship-card", "data-uid": s.uid, style: `border-left-color:${playerColour(s.owner)}`,
      onmouseenter: () => setHighlight([s.uid]), onmouseleave: () => setHighlight([]),
    },
    el("div", { class: "ship-title", text: `${s.name} #${s.uid} · P${s.owner}${flags ? ` · ${flags}` : ""}` }),
    row("speed", String(s.speed)),
    row("shields", s.shields.map(([z, n]) => `${z} ${n}`).join(" · ")),
    row("tokens", s.tokens.map(([t, st]) => `${t} (${st})`).join(", ") || "none"),
    row("damage", damage),
    row("dials", dials + (s.revealed_dial ? ` · revealed: ${s.revealed_dial}` : "")),
    row("command tokens", s.command_tokens.join(", ") || "none"));
  });
  $("ships").replaceChildren(el("h3", { text: "Ships" }), ...cards);
  applyHighlight();
}

// The list of squadrons, in a game that has any (none: the panel is not shown).
function renderSquadrons() {
  const sc = S.scene;
  const box = $("squadrons");
  const squadrons = sc.squadrons || [];
  box.hidden = squadrons.length === 0;
  const cards = squadrons.map((s) => {
    const flags = [s.destroyed ? "destroyed" : null, s.activated ? "activated" : null,
      s.engaged.length ? `engaged with ${s.engaged.map((uid) => `#${uid}`).join(", ")}` : null].filter(Boolean);
    const tokens = s.tokens.map(([t, st]) => `${t} (${st})`).join(", ");
    return el("div", {
      class: "ship-card", "data-uid": s.uid, style: `border-left-color:${playerColour(s.owner)}`,
      onmouseenter: () => setHighlight([s.uid]), onmouseleave: () => setHighlight([]),
    },
    el("div", { class: "ship-title", text: [`${s.title} #${s.uid}`, `P${s.owner}`, ...flags].join(" · ") }),
    el("div", { text: `hull ${s.hull} of ${s.max_hull}${tokens ? ` · tokens ${tokens}` : ""}` }));
  });
  box.replaceChildren(el("h3", { text: "Squadrons" }), ...cards);
  applyHighlight();
}

function renderEvents() {
  const events = S.scene.events;
  const items = events.map((e) => el("li", {}, el("span", { class: "k", text: e.kind }), ` ${fmt(e.data)}`));
  $("events").replaceChildren(...items.reverse());
}

function renderBar() {
  const sc = S.scene;
  $("cursor").textContent = `${sc.cursor} / ${sc.length}`;
  $("btn-back").disabled = sc.cursor === 0;
  $("btn-start").disabled = sc.cursor === 0;
  $("btn-end").disabled = sc.cursor === sc.length;
  const jump = $("round-jump");
  const current = sc.rounds.filter(([, i]) => i <= sc.cursor).map(([r]) => r).pop();
  jump.replaceChildren(...sc.rounds.map(([r, i]) => el("option", { value: i, text: `Round ${r}`, selected: r === current })));
  const players = sc.players.map((p) => p.index);
  $("view-buttons").replaceChildren(...[...players, ALL].map((v) => el("button", {
    id: `view-${v}`, type: "button", "aria-pressed": String(S.view === v), onclick: () => setView(v), text: viewName(v),
  })));
  if (!$("seat-pickers").children.length) buildSeatPickers(sc.seats);
  renderPlayButton();
}

function renderPlayButton() {
  $("btn-play").textContent = S.playing ? "Pause" : "Play";
  $("btn-play").setAttribute("aria-pressed", String(S.playing));
}

// The style select follows its seat: the seat's styles, or one blank disabled choice when it has none.
function fillStyleSelect(i, style) {
  const choices = S.options.styles[$(`seat-${i}`).value] || [];
  const select = $(`style-${i}`);
  select.disabled = choices.length === 0;
  select.replaceChildren(...(choices.length ? choices : [["", ""]]).map(([name, label]) =>
    el("option", { value: name, text: label, selected: name === style })));
}

function buildSeatPickers(seats) {
  const names = S.options.seats;
  const warnings = [];
  const parsed = seats.map((full) => {
    const at = full.indexOf(STYLE_SEP);
    const [base, style] = at < 0 ? [full, NEUTRAL] : [full.slice(0, at), full.slice(at + STYLE_SEP.length)];
    if (!names.includes(base)) {
      warnings.push(`seat '${base}' isn't installed here; using ${HUMAN}`);
      return [HUMAN, NEUTRAL];
    }
    if (at >= 0 && !(S.options.styles[base] || []).some(([name]) => name === style)) {
      warnings.push(`seat '${base}' has no style '${style}' here; using ${NEUTRAL}`);
      return [base, NEUTRAL];
    }
    return [base, style];
  });
  if (warnings.length) setStatus(warnings.join("; "), "warning");
  $("seat-pickers").replaceChildren(...parsed.map(([base, style], i) => el("label", {}, `P${i} `,
    el("select", { id: `seat-${i}`, onchange: () => fillStyleSelect(i, NEUTRAL) },
      ...names.map((n) => el("option", { value: n, text: n, selected: n === base }))),
    el("select", { id: `style-${i}`, title: "Play style" }))));
  parsed.forEach(([, style], i) => fillStyleSelect(i, style));
}

// ---------- setup ----------

function applyConfigStyle(c) {
  for (const [k, v] of Object.entries(c.ui || {})) document.documentElement.style.setProperty(`--ui-${k}`, v);
}

function buildStaticControls() {
  const o = S.options;
  const c = S.config;
  const fill = (id, values) => $(id).replaceChildren(...values.map((v) => el("option", { value: v, text: v })));
  fill("new-scenario", o.scenarios);
  fill("new-ruleset", o.rulesets);
  $("new-ruleset").addEventListener("change", buildFeatureBoxes);
  buildFeatureBoxes();
  fill("speed", c.playback_speeds);
  $("overlay-boxes").replaceChildren(...OVERLAYS.map((name) => el("label", {},
    el("input", { id: `overlay-${name}`, type: "checkbox", checked: S.overlays[name], onchange: (ev) => {
      S.overlays[name] = ev.target.checked;
      applyOverlays();
    } }), ` ${name}`)));

  $("help-toggle").addEventListener("click", () => setHelp($("help").hidden, true));
  $("help-close").addEventListener("click", () => setHelp(false, true));
  setHelp(!helpDismissed(), false);
  $("new-form").addEventListener("submit", newGame);
  $("load-file").addEventListener("change", pickRecordFile);
  $("load-go").addEventListener("click", loadRecord);
  $("save-record").addEventListener("click", saveRecord);
  $("btn-start").addEventListener("click", () => seek(0));
  $("btn-back").addEventListener("click", back);
  $("btn-forward").addEventListener("click", forward);
  $("btn-end").addEventListener("click", () => seek(S.scene.length));
  $("btn-play").addEventListener("click", () => (S.playing ? stopPlayback() : startPlayback()));
  $("round-jump").addEventListener("change", (ev) => seek(Number(ev.target.value)));
}

async function init() {
  const opts = await api("/api/options");
  S.options = opts;
  $("geometry").textContent = `geometry: ${opts.geometry}`;
  S.config = opts.config;
  S.overlays = { ...opts.config.overlays };
  applyConfigStyle(S.config);
  buildStaticControls();
  await refresh();
}

enqueue(init);
