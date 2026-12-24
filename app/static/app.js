"use strict";

const REFRESH_MS = 10000;
const SVG_NS = "http://www.w3.org/2000/svg";
const tip = document.getElementById("tip");

/* ---------- small helpers (all text goes through textContent, never innerHTML) ---------- */

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) node.append(child);
  return node;
}

function svg(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

function ago(isoOrEpoch) {
  const t = typeof isoOrEpoch === "number" ? isoOrEpoch * 1000 : Date.parse(isoOrEpoch);
  const s = Math.max(0, Math.round((Date.now() - t) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

function duration(seconds) {
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  return `${(seconds / 3600).toFixed(1)} h`;
}

const clock = (epoch) => new Date(epoch * 1000).toLocaleTimeString();
const stamp = (epoch) => new Date(epoch * 1000).toLocaleString();

/* ---------- status chip: icon + label, never colour alone ---------- */

const STATUS = {
  up: { label: "Up", color: "var(--good)", glyph: "M5 8.5l2.2 2.2L11 6.5" },
  down: { label: "Down", color: "var(--critical)", glyph: "M5.5 5.5l5 5M10.5 5.5l-5 5" },
  unknown: { label: "Pending", color: "var(--unknown)", glyph: "M8 5v3.5M8 11h.01" },
};

function chip(status, label) {
  const s = STATUS[status] || STATUS.unknown;
  const icon = svg("svg", { width: 16, height: 16, viewBox: "0 0 16 16", "aria-hidden": "true" });
  icon.append(svg("circle", { cx: 8, cy: 8, r: 8, fill: s.color }));
  icon.append(svg("path", { d: s.glyph, fill: "none", stroke: "#fff", "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round" }));
  return el("span", { class: "chip" }, icon, label || s.label);
}

/* ---------- sparkline: latency line, red ticks where a check failed ---------- */

function sparkline(recent) {
  const W = 300, H = 56, PAD = 6, BASE = H - 8;
  const root = svg("svg", { class: "spark", viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img" });
  const okLatencies = recent.filter((c) => c.ok && c.latency_ms != null).map((c) => c.latency_ms);
  const summary = recent.length
    ? `Latency over the last ${recent.length} checks. ${recent.filter((c) => !c.ok).length} failed.`
    : "No checks yet.";
  root.setAttribute("aria-label", summary);
  root.append(svg("line", { class: "base", x1: 0, y1: BASE + 4, x2: W, y2: BASE + 4 }));
  if (!recent.length) return root;

  const max = Math.max(100, ...okLatencies);
  const x = (i) => (recent.length === 1 ? W / 2 : PAD + (i * (W - 2 * PAD)) / (recent.length - 1));
  const y = (ms) => BASE - (ms / max) * (BASE - PAD);

  let segment = [];
  const flush = () => {
    if (segment.length > 1) root.append(svg("polyline", { class: "line", points: segment.join(" ") }));
    else if (segment.length === 1) {
      const [px, py] = segment[0].split(",");
      root.append(svg("circle", { cx: px, cy: py, r: 2.5, fill: "var(--series)" }));
    }
    segment = [];
  };
  recent.forEach((c, i) => {
    if (c.ok && c.latency_ms != null) segment.push(`${x(i).toFixed(1)},${y(c.latency_ms).toFixed(1)}`);
    else {
      flush();
      root.append(svg("line", { class: "down", x1: x(i), y1: BASE - 6, x2: x(i), y2: BASE + 4 }));
    }
  });
  flush();

  const cross = svg("line", { class: "cross", y1: 0, y2: H, visibility: "hidden" });
  root.append(cross);

  const show = (event) => {
    const box = root.getBoundingClientRect();
    const frac = (event.clientX - box.left) / box.width;
    const i = Math.min(recent.length - 1, Math.max(0, Math.round(((frac * W - PAD) / (W - 2 * PAD)) * (recent.length - 1))));
    const c = recent[i];
    cross.setAttribute("x1", x(i));
    cross.setAttribute("x2", x(i));
    cross.setAttribute("visibility", "visible");
    tip.textContent = `${clock(c.ts)} \u00b7 ${c.ok ? `${c.latency_ms} ms` : `Down (${c.error || "failed"})`}`;
    tip.hidden = false;
    tip.style.left = `${Math.min(event.clientX + 14, window.innerWidth - tip.offsetWidth - 8)}px`;
    tip.style.top = `${event.clientY + 14}px`;
  };
  const hide = () => {
    cross.setAttribute("visibility", "hidden");
    tip.hidden = true;
  };
  root.addEventListener("pointermove", show);
  root.addEventListener("pointerleave", hide);
  return root;
}

/* ---------- rendering ---------- */

function card(t) {
  const link = el("a", { href: t.url, target: "_blank", rel: "noopener noreferrer" }, t.url);
  const head = el("div", { class: "card-head" }, el("div", {}, el("h3", {}, t.name), link), chip(t.status));
  const latency = t.latency_ms != null ? `${Math.round(t.latency_ms)} ms` : "\u2013";
  const uptime = t.uptime_24h != null ? `${t.uptime_24h}%` : "\u2013";
  const metrics = el(
    "div", { class: "metrics" },
    el("div", { class: "metric" }, el("span", { class: "metric-value" }, latency), el("span", { class: "metric-label" }, "Latency")),
    el("div", { class: "metric" }, el("span", { class: "metric-value" }, uptime), el("span", { class: "metric-label" }, "Uptime (24h)")),
  );
  const node = el("article", { class: "card" }, head, metrics, sparkline(t.recent));
  if (t.status === "down" && t.error) node.append(el("div", { class: "err" }, t.error));
  node.append(el("div", { class: "meta" }, t.last_checked ? `Checked ${ago(t.last_checked)}` : "Waiting for first check"));
  return node;
}

function renderTargets(targets) {
  document.getElementById("targets").replaceChildren(...targets.map(card));

  const up = targets.filter((t) => t.status === "up").length;
  document.getElementById("tile-up").textContent = `${up} / ${targets.length}`;
  const lat = targets.filter((t) => t.status === "up" && t.latency_ms != null).map((t) => t.latency_ms);
  document.getElementById("tile-latency").textContent = lat.length
    ? `${Math.round(lat.reduce((a, b) => a + b, 0) / lat.length)} ms`
    : "\u2013";
  const newest = targets.map((t) => t.last_checked).filter(Boolean).sort().pop();
  document.getElementById("sub").textContent = newest
    ? `Last check ${ago(newest)} \u00b7 refreshes every ${REFRESH_MS / 1000}s`
    : "Waiting for the first check\u2026";
}

function renderIncidents(incidents) {
  const body = document.getElementById("incidents");
  document.getElementById("tile-incidents").textContent = incidents.filter((i) => i.ongoing).length;
  if (!incidents.length) {
    body.replaceChildren(el("tr", {}, el("td", { class: "empty", colspan: 5 }, "No incidents recorded.")));
    return;
  }
  body.replaceChildren(
    ...incidents.map((i) =>
      el(
        "tr", {},
        el("td", {}, i.target_name),
        el("td", {}, stamp(i.started_at)),
        el("td", {}, duration(i.duration_s)),
        el("td", {}, i.ongoing ? chip("down", "Ongoing") : chip("up", "Resolved")),
        el("td", {}, i.last_error || ""),
      ),
    ),
  );
}

async function getJSON(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) throw new Error(`${path} returned ${res.status}`);
  return res.json();
}

async function refresh() {
  try {
    const [targets, incidents] = await Promise.all([getJSON("/api/targets"), getJSON("/api/incidents?limit=20")]);
    renderTargets(targets);
    renderIncidents(incidents);
  } catch (err) {
    document.getElementById("sub").textContent = "Could not reach the API. Retrying\u2026";
    console.error(err);
  }
}

document.getElementById("check-now").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    await getJSON("/api/check-now", { method: "POST" });
  } catch (err) {
    console.error(err);
  }
  await refresh();
  button.disabled = false;
});

refresh();
setInterval(refresh, REFRESH_MS);
