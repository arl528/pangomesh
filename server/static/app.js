"use strict";
// PangoMesh tracker front end. Team view (logged in): exact positions, tracks, gateway + relay status, and
// gateway / relay positions set by hand. Public view (no login): coarse cells, delayed (only when the server
// allows anonymous viewing).
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#e377c2"];

const map = L.map("map", { worldCopyJump: true }).setView([0, 0], 2);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19, attribution: "&copy; OpenStreetMap contributors",
}).addTo(map);
const layer = L.layerGroup().addTo(map);       // tags, sites, links (redrawn on every refresh)
const placeLayer = L.layerGroup().addTo(map);  // the marker being placed

let st = null, selected = null, fitted = false, placing = null;

// ---------------------------------------------------------------- wording helpers
const hex4 = (n) => n.toString(16).toUpperCase().padStart(4, "0");
function utc(t) { return new Date(t * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC"; }
function clock(t) {
  const d = new Date(t * 1000), today = new Date().toDateString() === d.toDateString();
  return d.toLocaleString([], today ? { hour: "2-digit", minute: "2-digit" }
                                    : { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}
function ago(t) {
  if (t == null) return "";
  const s = st.now_utc - t;
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 48 * 3600) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}
// "12 min ago (14:32)", exact UTC on hover
function when(t) {
  if (t == null) return `<span class="muted">unknown</span>`;
  return `<span title="${utc(t)}">${ago(t)} <span class="muted">(${esc(clock(t))})</span></span>`;
}
function battery(v) {
  if (v == null || v <= 2.0) return `<span class="muted">battery not measured</span>`;
  const [cls, word] = v >= 3.5 ? ["ok", "good"] : v >= 3.3 ? ["warn", "low"] : ["bad", "very low"];
  return `battery <span class="${cls}">${word}</span> <span class="muted">(${v.toFixed(2)} V)</span>`;
}
function signal(rssi) {
  if (rssi == null) return "";
  const [cls, word] = rssi >= -90 ? ["ok", "strong"] : rssi >= -110 ? ["ok", "good"] : ["warn", "weak"];
  return `<span class="${cls}">${word} signal</span> <span class="muted">(${rssi} dBm)</span>`;
}
function relayPath(h) {
  if (h === 1) return "talks directly to the gateway";
  if (h > 1) return `goes through ${h - 1} other relay${h === 2 ? "" : "s"}`;
  return "";
}
function color(i) { return COLORS[i % COLORS.length]; }
const siteOf = (kind, hex) => (st.sites || []).find((s) => s.kind === kind && s.hex === hex);

async function api(path, opts) {
  const r = await fetch(path, Object.assign({ credentials: "same-origin" }, opts || {}));
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// ---------------------------------------------------------------- refresh
async function refresh() {
  try {
    st = await api("/api/state?fake=0");
  } catch (e) {
    if (e.message === "login required") {
      $("updated").textContent = "Log in to see the map.";
      if (!$("logindlg").open) { $("loginerr").textContent = ""; $("logindlg").showModal(); }
      return;
    }
    $("updated").textContent = "Could not update: " + e.message;
    return;
  }
  const team = st.mode === "team";
  $("mode").hidden = team;
  $("mode").textContent = "public view";
  $("who").textContent = st.user ? `Logged in as ${st.user}` : "";
  $("loginbtn").hidden = !!st.user;
  $("logoutbtn").hidden = !st.user;
  $("teamonly").hidden = !team;
  if (!team) stopPlacing();
  $("notice").textContent = team ? "" :
    `Public view: positions are shown as ~${Math.round(st.public_rule.grid_deg * 111)} km squares and only after ` +
    `${st.public_rule.delay_h} h, to protect the animals from poaching.`;
  renderTags(team);
  if (team) { renderNetwork(); renderMessages(); }
  await drawMap(team);
  $("updated").textContent = "Updated at " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) +
    ", refreshes every minute.";
}

// ---------------------------------------------------------------- side panel
function renderTags(team) {
  if (!st.tags.length) {
    $("tags").innerHTML = `<p class="muted small">${team ? "No tag heard yet. Points appear here when the gateway sends its next message." : "Nothing public yet (positions appear after the delay)."}</p>`;
    return;
  }
  $("tags").innerHTML = st.tags.map((t, i) => {
    let pos;
    if (t.lat == null) pos = `<span class="warn">no GPS position yet</span>`;
    else if (team) pos = `GPS position ${when(t.fix_utc)}<br><span class="muted">${t.lat.toFixed(5)}, ${t.lon.toFixed(5)}</span>` +
      (t.has_fix_now ? "" : `<br><span class="warn">its latest beacon had no GPS fix</span>`);
    else pos = `somewhere near ${t.lat.toFixed(2)}, ${t.lon.toFixed(2)} <span class="muted">(${new Date(t.fix_utc * 1000).toISOString().slice(0, 10)})</span>`;
    return `<div class="card${selected === t.hex ? " sel" : ""}" data-tag="${esc(t.hex)}">
      <div class="t"><span class="c${i % COLORS.length}">&#9679;</span> Tag ${esc(t.hex)}</div>
      <div class="small">last heard ${team ? when(t.last_heard_utc) : new Date(t.last_heard_utc * 1000).toISOString().slice(0, 10)}</div>
      <div class="small">${battery(t.vbat)}</div>
      <div class="small">${pos}</div></div>`;
  }).join("");
  for (const el of document.querySelectorAll("#tags .card")) {
    el.onclick = () => { selected = selected === el.dataset.tag ? null : el.dataset.tag; refresh(); };
  }
}

function positionLine(kind, hex) {
  const s = siteOf(kind, hex);
  const btn = (act, label) => `<button type="button" class="link" data-act="${act}" data-kind="${kind}" data-id="${esc(hex)}">${label}</button>`;
  if (!s) return `<div class="small pos"><span class="muted">position not set</span> ${btn("place", "Set position")}</div>`;
  return `<div class="small pos">position ${s.lat.toFixed(5)}, ${s.lon.toFixed(5)}${s.note ? ` &middot; ${esc(s.note)}` : ""}
    <span class="muted" title="${utc(s.set_utc)}">(set ${ago(s.set_utc)}${s.set_by ? " by " + esc(s.set_by) : ""})</span>
    ${btn("place", "Move")} ${btn("clear", "Remove")}</div>`;
}

function renderNetwork() {
  const gws = (st.gateways || []).map((g) => g.hex);
  for (const s of st.sites || []) if (s.kind === "gateway" && !gws.includes(s.hex)) gws.push(s.hex);
  const rels = [...new Set((st.relays || []).map((r) => r.hex))];
  for (const s of st.sites || []) if (s.kind === "relay" && !rels.includes(s.hex)) rels.push(s.hex);
  let h = "";
  for (const hex of gws) {
    const g = (st.gateways || []).find((x) => x.hex === hex);
    let status = `<span class="muted">no message received yet</span>`;
    if (g && g.last_message_utc != null) {
      const age = st.now_utc - g.last_message_utc;
      const [cls, word] = age < 75 * 60 ? ["ok", "Sending normally"] : age < 3 * 3600 ? ["warn", "Late"] : ["bad", "Silent"];
      status = `<span class="${cls}">${word}</span>: last message ${when(g.last_message_utc)}`;
    }
    let heard = "";
    if (g && Array.isArray(g.relays_in_last_report))
      heard = g.relays_in_last_report.length
        ? `<div class="small">relays in its last message: ${g.relays_in_last_report.map(esc).join(", ")}</div>`
        : `<div class="small warn">no relay heard in its last message</div>`;
    h += `<div class="card"><div class="t"><span class="pin gw">GW</span> Gateway ${esc(hex)}</div>
      <div class="small">${status}</div>${g ? `<div class="small muted">${g.messages} message${g.messages === 1 ? "" : "s"} received</div>` : ""}
      ${heard}${positionLine("gateway", hex)}</div>`;
  }
  for (const hex of rels) {
    const r = (st.relays || []).find((x) => x.hex === hex);
    let body = `<div class="small muted">not reported by a gateway yet</div>`;
    if (r) {
      const stale = st.now_utc - r.last_heard_utc > 2 * 3600;
      const g = (st.gateways || []).find((x) => x.hex === r.gateway);
      const inLast = g && Array.isArray(g.relays_in_last_report) ? g.relays_in_last_report.includes(r.hex) : true;
      body = `<div class="small">${stale ? `<span class="bad">not heard for ${ago(r.last_heard_utc).replace(" ago", "")}</span>`
                                         : `heard by gateway ${esc(r.gateway)} ${r.age_capped ? "&ge; " : ""}${when(r.last_heard_utc)}`}</div>
        <div class="small">${relayPath(r.hops)}${r.hops ? ", " : ""}${signal(r.rssi)}</div>
        ${inLast ? "" : `<div class="small warn">missing from the gateway's last message</div>`}`;
    }
    h += `<div class="card"><div class="t"><span class="pin relay">R</span> Relay ${esc(hex)}</div>${body}${positionLine("relay", hex)}</div>`;
  }
  $("network").innerHTML = h || `<p class="muted small">Nothing yet. The gateway appears with its first message; you can already place it below.</p>`;
  for (const b of document.querySelectorAll("#network button[data-act]")) {
    b.onclick = (ev) => {
      ev.stopPropagation();
      if (b.dataset.act === "place") startPlacing(b.dataset.kind, b.dataset.id);
      else clearSite(b.dataset.kind, b.dataset.id);
    };
  }
}

function renderMessages() {
  const rows = (st.messages || []).map((m) => {
    let what;
    if (m.decode_error) what = `<span class="bad">could not be read</span>`;
    else {
      const parts = [m.n ? `${m.n} point${m.n === 1 ? "" : "s"}` : "no new point"];
      if (m.n_relays != null) parts.push(`${m.n_relays} relay${m.n_relays === 1 ? "" : "s"}`);
      what = parts.join(", ");
    }
    const t = m.received_utc || m.pack_time;
    return `<tr title="${esc(m.hex)}"><td>${t ? when(t) : "?"}</td><td>${what}</td><td class="muted">${m.size} bytes</td></tr>`;
  });
  $("messages").innerHTML = rows.length ? `<table>${rows.join("")}</table>` : `<p class="muted small">No message yet.</p>`;
}

// ---------------------------------------------------------------- placing a gateway / relay
function startPlacing(kind, hex) {
  placing = { kind, hex };
  const s = siteOf(kind, hex);
  const c = s ? L.latLng(s.lat, s.lon) : map.getCenter();
  $("placetitle").textContent = `Position of ${kind} ${hex}`;
  $("plat").value = c.lat.toFixed(6);
  $("plon").value = c.lng.toFixed(6);
  $("pnote").value = s && s.note ? s.note : "";
  $("placeerr").textContent = "";
  $("placer").hidden = false;
  map.getContainer().classList.add("placing");
  showPlaceMarker();
  if (s) map.setView(c, Math.max(map.getZoom(), 15));
  $("placer").scrollIntoView({ block: "nearest" });
}
function stopPlacing() {
  placing = null;
  placeLayer.clearLayers();
  $("placer").hidden = true;
  map.getContainer().classList.remove("placing");
}
function readPlace() {
  const lat = Number($("plat").value.trim().replace(",", ".")), lon = Number($("plon").value.trim().replace(",", "."));
  return Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? [lat, lon] : null;
}
function showPlaceMarker() {
  placeLayer.clearLayers();
  const p = readPlace();
  if (!placing || !p) return;
  const m = L.marker(p, { draggable: true, icon: pinIcon(placing.kind, placing.hex, true) }).addTo(placeLayer);
  m.on("dragend", () => { const ll = m.getLatLng(); $("plat").value = ll.lat.toFixed(6); $("plon").value = ll.lng.toFixed(6); });
}
map.on("click", (ev) => {
  if (!placing) return;
  $("plat").value = ev.latlng.lat.toFixed(6);
  $("plon").value = ev.latlng.wrap().lng.toFixed(6);
  showPlaceMarker();
});
$("plat").oninput = showPlaceMarker;
$("plon").oninput = showPlaceMarker;
$("placecancel").onclick = stopPlacing;
$("placesave").onclick = async () => {
  if (!placing) return;
  const p = readPlace();
  if (!p) { $("placeerr").textContent = "Latitude must be -90 to 90 and longitude -180 to 180."; return; }
  $("placesave").disabled = true;
  try {
    await post("/api/site", { kind: placing.kind, id: placing.hex, lat: p[0], lon: p[1], note: $("pnote").value });
    stopPlacing();
    await refresh();
  } catch (e) {
    $("placeerr").textContent = e.message;
  } finally {
    $("placesave").disabled = false;
  }
};
async function clearSite(kind, hex) {
  if (!confirm(`Remove the position of ${kind} ${hex}?`)) return;
  try { await post("/api/site/clear", { kind, id: hex }); } catch (e) { alert("Could not remove: " + e.message); }
  refresh();
}
$("addsite").onsubmit = (ev) => {
  ev.preventDefault();
  const id = $("addid").value.trim().toUpperCase();
  if (!/^[0-9A-F]{1,4}$/.test(id) || parseInt(id, 16) === 0) { alert("The ID is 1 to 4 hex digits, e.g. 22D6."); return; }
  startPlacing($("addkind").value, hex4(parseInt(id, 16)));
  $("addid").value = "";
};

// ---------------------------------------------------------------- map
function pinIcon(kind, hex, editing) {
  const cls = kind === "gateway" ? "gw" : "relay";
  return L.divIcon({ className: "site-icon", html: `<div class="pin ${cls}${editing ? " editing" : ""}">${kind === "gateway" ? "GW" : "R"} ${esc(hex)}</div>`,
                     iconSize: [72, 22], iconAnchor: [36, 11] });
}

async function drawMap(team) {
  layer.clearLayers();
  const pub = team ? "" : "&view=public";
  const bounds = [];
  for (let i = 0; i < st.tags.length; i++) {
    const t = st.tags[i];
    if (t.lat == null) continue;
    const c = color(i);
    if (!team || selected == null || selected === t.hex) {
      const tr = await api(`/api/track/${t.hex}?fake=0${pub}`).catch(() => ({ points: [] }));
      const pts = tr.points.map((p) => [p.lat, p.lon]);
      if (pts.length > 1) L.polyline(pts, { color: c, weight: team ? 2 : 1, opacity: 0.7, dashArray: team ? null : "4 4" }).addTo(layer);
      if (team) for (const p of tr.points.slice(0, -1)) {
        L.circleMarker([p.lat, p.lon], { radius: 2, color: c, weight: 1 }).bindTooltip(`${clock(p.t)} (${ago(p.t)})`).addTo(layer);
      }
    }
    const popup = `<b>Tag ${esc(t.hex)}</b><br>last heard ${team ? when(t.last_heard_utc) : new Date(t.last_heard_utc * 1000).toISOString().slice(0, 10)}<br>${battery(t.vbat)}`;
    if (team) {
      L.circleMarker([t.lat, t.lon], { radius: 8, color: "#fff", weight: 2, fillColor: c, fillOpacity: 1 })
        .bindPopup(popup + `<br>GPS position ${when(t.fix_utc)}`).addTo(layer);
    } else {
      const h = t.coarse_grid_deg / 2;
      L.rectangle([[t.lat - h, t.lon - h], [t.lat + h, t.lon + h]], { color: c, weight: 1, fillOpacity: 0.25 })
        .bindPopup(popup + `<br>somewhere in this ~${Math.round(t.coarse_grid_deg * 111)} km square`).addTo(layer);
    }
    if (selected == null || selected === t.hex) bounds.push([t.lat, t.lon]);
  }
  if (team) {
    // relay -> gateway links (both positions known): solid = direct, dashed = through another relay
    for (const r of st.relays || []) {
      const a = siteOf("relay", r.hex), b = siteOf("gateway", r.gateway);
      if (!a || !b) continue;
      const stale = st.now_utc - r.last_heard_utc > 2 * 3600;
      L.polyline([[a.lat, a.lon], [b.lat, b.lon]], { color: stale ? "#b3261e" : "#1f6f50", weight: 2, opacity: 0.8,
        dashArray: r.hops === 1 ? null : "6 6" })
        .bindTooltip(`Relay ${esc(r.hex)} &rarr; gateway ${esc(r.gateway)}: ${relayPath(r.hops)}`).addTo(layer);
    }
    for (const s of st.sites || []) {
      if (placing && placing.kind === s.kind && placing.hex === s.hex) continue;   // shown by the placing marker
      L.marker([s.lat, s.lon], { icon: pinIcon(s.kind, s.hex, false), keyboard: false })
        .bindPopup(`<b>${s.kind === "gateway" ? "Gateway" : "Relay"} ${esc(s.hex)}</b>${s.note ? "<br>" + esc(s.note) : ""}<br>${s.lat.toFixed(5)}, ${s.lon.toFixed(5)}`)
        .addTo(layer);
      if (selected == null) bounds.push([s.lat, s.lon]);
    }
  }
  if (bounds.length && (!fitted || selected)) {
    map.fitBounds(L.latLngBounds(bounds).pad(0.3), { maxZoom: team ? 16 : 10 });
    fitted = true;
  }
}

// ---------------------------------------------------------------- login
$("loginbtn").onclick = () => { $("loginerr").textContent = ""; $("logindlg").showModal(); };
$("logincancel").onclick = () => $("logindlg").close();
$("loginform").onsubmit = async (ev) => {
  ev.preventDefault();
  const f = new FormData(ev.target);
  try {
    await post("/api/login", { user: f.get("user"), password: f.get("password") });
    $("logindlg").close(); ev.target.reset(); fitted = false; refresh();
  } catch (e) { $("loginerr").textContent = e.message; }
};
$("logoutbtn").onclick = async () => {
  await post("/api/logout", {});
  stopPlacing(); fitted = false; refresh();
};

refresh();
setInterval(refresh, 60000);
