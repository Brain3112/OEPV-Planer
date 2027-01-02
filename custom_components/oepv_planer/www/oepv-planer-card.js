// SPDX-License-Identifier: EUPL-1.2
/**
 * OEPV-Planer dashboard module. One file, no bundler or external scripts.
 * Sections: rendering helpers, route/settings card, board, compact card and editor.
 * Provider calls and access checks belong to the HA integration. See docs/Entwicklung.md.
 */
// Escape user and provider text at the HTML boundary. URLs need separate validation.
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
// All cards on the page use the same HA clock. Recalculate from the raw
// browser clock on each accepted reply, never from an already corrected time.
let clockOffset = 0;
function syncClock(reply) {
  if (Number.isFinite(reply?.serverTime))
    clockOffset = reply.serverTime - Date.now() / 1000;
}
const now = () => Math.floor(Date.now() / 1000 + clockOffset),
  clockFormat = new Intl.DateTimeFormat("de-DE", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Europe/Berlin",
  }),
  dayFormat = new Intl.DateTimeFormat("de-DE", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "Europe/Berlin",
  }),
  fmt = (t, opt) =>
    t ? (opt ? dayFormat : clockFormat).format(t * 1000) : "–";
const date = (t) =>
    fmt(t, { day: "2-digit", month: "2-digit", year: "numeric" }),
  time = (t) =>
    fmt(t) + (date(t) !== date(now()) ? " " + date(t).slice(0, 6) : "");
const iso = (t) => {
  let [d, m, y] = date(t).split(".");
  return y + "-" + m + "-" + d + "T" + fmt(t);
};
const mins = (t) =>
  Math.floor(t / 60) + (t % 60 ? " min " + (t % 60) + " s" : " min");
const btn = (a, s, on = false) =>
  '<button data-act="' +
  esc(a) +
  '" class="' +
  (on ? "on" : "") +
  '">' +
  esc(s) +
  "</button>";
const badge = (s) => '<b class="tag">' + esc(s) + "</b>";
const track = (p) =>
  p.track
    ? '<span class="' +
      (p.old && p.track !== p.old ? "warn" : "") +
      '">Gl. ' +
      esc(p.track) +
      (p.old && p.track !== p.old ? " statt " + esc(p.old) : "") +
      "</span>"
    : "";
function clock(t, plan) {
  return t === plan
    ? time(t)
    : "<s>" +
        time(plan) +
        "</s> " +
        time(t) +
        " <small>" +
        (t > plan ? "+" : "") +
        Math.round((t - plan) / 60) +
        " min</small>";
}
function status(l) {
  if (!l.ride) return "Fußweg";
  let kinds = [l.a.depKind, l.b.arrKind];
  if (l.conflict) return "Ausfall gemeldet";
  if (kinds.includes("INCONSISTENT_RT")) return "Zeit unsicher";
  if (kinds.includes("NO_RT_DATA") || kinds.includes(undefined))
    return "keine Echtzeitdaten";
  if (
    l.start === l.planStart &&
    l.end === l.planEnd &&
    kinds.every((k) => k === "OBSERVED")
  )
    return "pünktlich";
  return kinds.includes("PROPAGATED") ? "geschätzt" : "Prognose";
}
function transfer(c, stale) {
  if (stale) return esc(c.at.name) + " · Umstieg neu prüfen";
  return (
    '<span class="' +
    (c.tight ? "warn" : "") +
    '">' +
    esc(c.at.name) +
    " · " +
    mins(c.gap) +
    (c.planned !== c.gap ? " statt " + mins(c.planned) : "") +
    (c.walk ? " · " + mins(c.walk) + " Weg" : "") +
    (c.walk ? " · " + mins(c.buffer ?? c.gap - c.walk) + " Puffer" : "") +
    (c.tight ? " · knapp" : "") +
    "</span>"
  );
}
// Settings come from the WebSocket as JSON data, including nested lists.
function copySettings(cfg) {
  return typeof structuredClone === "function"
    ? structuredClone(cfg)
    : JSON.parse(JSON.stringify(cfg));
}
// Draw the approach to the boarding stop only. Receipt time bounds freshness,
// but cannot tell us when the provider actually measured the train position.
function approach(j, stale) {
  let l = j?.legs.find((x) => x.before?.length),
    p = l?.before || [],
    at = now();
  if (!p.length) return "<small>Keine bestätigte Position</small>";
  let i = p.length - 1;
  for (; i >= 0; i--) {
    const x = p[i];
    if (x.depKind === "OBSERVED" && x.dep <= at && !x.cancelled) break;
  }
  let next = p[i + 1] || l.a,
    depart = p[i]?.dep,
    arrival =
      next.arrKind === "PREDICTED"
        ? next.arr
        : depart + next.arrPlan - p[i]?.depPlan;
  let estimate =
    i >= 0 &&
    !stale &&
    !l.reasons?.length &&
    !l.conflict &&
    !next.cancelled &&
    at < arrival &&
    next.arrKind !== "INCONSISTENT_RT" &&
    next.arrKind !== "OBSERVED";
  let s = estimate
    ? "Geschätzt zwischen " + p[i].name + " und " + next.name
    : i >= 0
      ? "Abfahrt bestätigt · " + p[i].name + " " + fmt(depart)
      : "Zulauf laut Fahrplan";
  const stops = [...p, l.a];
  const pos = l.position;
  let mark = null;
  const safe =
    !stale &&
    !l.conflict &&
    !l.reasons?.length &&
    !stops.some((x) => x.cancelled);
  if (
    safe &&
    pos &&
    pos.index >= i &&
    stops[pos.index] &&
    at >= pos.received &&
    at - pos.received < 90 &&
    at <= l.start &&
    (i < 0 || depart <= pos.received) &&
    (!pos.fraction || stops[pos.index + 1])
  ) {
    const where = pos.fraction
      ? "zwischen " +
        stops[pos.index].name +
        " und " +
        stops[pos.index + 1].name
      : "bei " + stops[pos.index].name;
    s =
      "bahn.jetzt · " +
      where +
      " · Abruf " +
      fmt(pos.received) +
      " · Messzeit unbekannt";
    mark = { k: pos.index, f: pos.fraction, tone: "reported" };
  } else if (safe && estimate) {
    mark = { k: i, f: (at - depart) / (arrival - depart), tone: "estimate" };
  } else if (safe && i < 0 && !pos) {
    for (let k = 0; k < p.length; k++) {
      const a = p[k].depPlan,
        b = stops[k + 1].arrPlan;
      if (
        a <= at &&
        at < b &&
        p[k].depKind !== "INCONSISTENT_RT" &&
        stops[k + 1].arrKind !== "OBSERVED" &&
        stops[k + 1].arrKind !== "INCONSISTENT_RT"
      ) {
        mark = { k, f: (at - a) / (b - a), tone: "schedule" };
        s =
          "Zulauf laut Fahrplan · rechnerisch zwischen " +
          p[k].name +
          " und " +
          stops[k + 1].name;
        break;
      }
    }
  }
  if (!safe && estimate)
    s = "Abfahrt bestätigt · " + p[i].name + " " + fmt(depart);
  const nodes = stops
    .map((x, k) => {
      const boarding = k === p.length;
      const marker =
        mark && k === mark.k
          ? '<strong aria-hidden="true" class="' +
            mark.tone +
            '" style="top:' +
            Math.round(100 * mark.f) +
            '%">🚆</strong>'
          : "";
      return (
        "<li" +
        (boarding ? ' class="boarding"' : "") +
        '><i aria-hidden="true"' +
        (k === i ? ' class="confirmed"' : "") +
        "></i>" +
        "<span>" +
        esc(x.name) +
        (x.cancelled ? ' <b class="warn">entfällt</b>' : "") +
        "</span>" +
        (boarding ? "<b>Einstieg</b>" : "") +
        marker +
        "</li>"
      );
    })
    .join("");
  return (
    '<div class="approach"><div class="legend"><span class="confirmed">Bestätigt</span><span class="estimate">Geschätzt</span><span class="schedule">Fahrplan</span>' +
    (mark?.tone === "reported"
      ? '<span class="reported">bahn.jetzt</span>'
      : "") +
    '</div><ol class="rail" aria-label="Zulauf zum Einstieg">' +
    nodes +
    '</ol><small class="railStatus">' +
    esc(s) +
    (mark?.tone === "reported"
      ? ""
      : pos
        ? at - pos.received >= 90
          ? " · bahn.jetzt: Abruf veraltet"
          : " · bahn.jetzt: Position unplausibel"
        : l.positionInfo
          ? " · bahn.jetzt: " + esc(l.positionInfo)
          : "") +
    "</small></div>"
  );
}
function liveStamp(d) {
  return Math.min(
    d?.stamp,
    ...["trip", "iris", "board"].map((k) => d?.stamps?.[k] ?? Infinity),
  );
}
function countdown(j, stale) {
  const delta = j.start - now();
  return stale
    ? ""
    : delta < 0
      ? "bereits begonnen"
      : (j.legs[0].ride ? "" : "Losgehen ") +
        "in " +
        Math.ceil(delta / 60) +
        " min";
}
function compact(j, n, stale) {
  let f = j.legs[0],
    z = j.legs[j.legs.length - 1],
    d = j.legs.find((x) => x.ride);
  let line = j.legs
    .map((l) =>
      l.ride
        ? badge(l.line)
        : "<small>zu Fuß " + mins(l.end - l.start) + "</small>",
    )
    .join(" → ");
  let label = j.legs.some((l) => l.conflict)
    ? "Ausfall prüfen"
    : stale
      ? "Stand veraltet"
      : !d
        ? "zu Fuß"
        : j.legs.some((l) => l.ride && status(l) === "keine Echtzeitdaten")
          ? j.legs.filter((l) => l.ride).length === 1
            ? "keine Echtzeitdaten"
            : "teils nur Fahrplan"
          : status(d);
  let cd = countdown(j, stale);
  return (
    '<button class="trip ' +
    (n ? "minor" : "") +
    '" data-act="trip:' +
    n +
    '"><span class="time">' +
    clock(j.start, f.planStart) +
    " → " +
    clock(j.end, z.planEnd) +
    "</span> " +
    (n ? "" : track(f.a)) +
    ' <small><span class="countdown">' +
    esc(cd) +
    "</span> · " +
    esc(label) +
    "</small></button>" +
    (n
      ? ""
      : "<div>" +
        line +
        "</div>" +
        (!f.ride && d
          ? "<small>" + esc(d.line) + " ab " + time(d.start) + "</small>"
          : "") +
        j.changes
          .filter((c) => c.tight)
          .map((c) => "<div>" + transfer(c, stale) + "</div>")
          .join(""))
  );
}
function detail(j, n, stale, alternatives = true) {
  let ci = 0,
    seen = false;
  return (
    "<section><h3>" +
    time(j.start) +
    " → " +
    time(j.end) +
    " · " +
    mins(j.end - j.start) +
    "</h3>" +
    j.legs
      .map((l) => {
        let html = "";
        if (l.ride && seen && !l.through) {
          let c = j.changes[ci];
          html +=
            "<p>" +
            transfer(c, stale) +
            " " +
            (alternatives && !stale && c.at.id
              ? btn("alt:" + n + ":" + ci, "Alternative planen")
              : "") +
            "</p>";
          ci++;
        }
        if (l.ride) seen = true;
        let via = l.via
          .map(
            (p) =>
              "<div>" +
              time(p.dep || p.arr) +
              " " +
              esc(p.name) +
              " " +
              track(p) +
              (p.cancelled ? " · entfällt" : "") +
              "</div>",
          )
          .join("");
        return (
          html +
          '<div class="leg">' +
          badge(l.line) +
          " " +
          esc(l.destination) +
          " · " +
          mins(l.end - l.start) +
          " " +
          (l.distance ? l.distance + " m" : "") +
          "<br>" +
          clock(l.start, l.planStart) +
          " " +
          esc(l.a.name) +
          " " +
          track(l.a) +
          (via
            ? "<details><summary>" +
              l.via.length +
              " Zwischenhalte</summary>" +
              via +
              "</details>"
            : "<br>") +
          clock(l.end, l.planEnd) +
          " " +
          esc(l.b.name) +
          " " +
          track(l.b) +
          "<br><small>" +
          esc(status(l)) +
          " " +
          esc(l.reasons?.join(" · ")) +
          "</small></div>"
        );
      })
      .join("") +
    "</section>"
  );
}
// The local stop diagram and the externally loaded destination map are distinct.
function mapView(j, osm, stale) {
  if (!osm) {
    const path = j.legs
      .flatMap((l) => [l.a, ...l.via, l.b])
      .filter((p, i, all) => !i || p.name !== all[i - 1].name);
    const ride = path
      .map(
        (p, i) =>
          '<li><i aria-hidden="true"></i><span>' +
          esc(p.name) +
          (p.cancelled ? ' <b class="warn">entfällt</b>' : "") +
          "</span>" +
          (i === 0
            ? "<b>Start</b>"
            : i === path.length - 1
              ? "<b>Ziel</b>"
              : "") +
          "</li>",
      )
      .join("");
    const line = j.legs.find((l) => l.before?.length)?.line;
    return (
      '<div class="schema"><div><h3>Zulauf zum Einstieg' +
      (line ? " · " + esc(line) : "") +
      "</h3>" +
      approach(j, stale) +
      '</div><div><h3>Deine Fahrt</h3><ol class="ridePath">' +
      ride +
      "</ol></div></div>"
    );
  }
  // Keep the map request independent of boarding, approach and intermediate stops.
  const end = j.legs.at(-1)?.b;
  if (
    !Number.isFinite(end?.lat) ||
    !Number.isFinite(end?.lon) ||
    Math.abs(end.lat) > 85.05 ||
    Math.abs(end.lon) > 180
  )
    return "Keine gültigen Zielkoordinaten verfügbar";
  const box = [
    end.lon - 0.005,
    end.lat - 0.005,
    end.lon + 0.005,
    end.lat + 0.005,
  ];
  return (
    '<iframe referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin" title="OpenStreetMap · Zielpunkt" loading="lazy" src="https://www.openstreetmap.org/export/embed.html?bbox=' +
    box.join(",") +
    "&amp;layer=mapnik&amp;marker=" +
    end.lat +
    "," +
    end.lon +
    '"></iframe><small>Kartenausschnitt mit Zielpunkt · © OpenStreetMap-Mitwirkende</small>'
  );
}
// Filter the snapshot locally. A page limits DOM work, never the JSON export.
const logPageSize = 50;
function incidentSource(row) {
  const name = row.key.split("/")[1];
  return name === "DB" || name === "DB IRIS" ? "IRIS" : name || "Sonstige";
}
function incidentSelection(p) {
  return p.rows.filter(
    (x) =>
      (!p.source || incidentSource(x) === p.source) &&
      (!p.status || (x.end == null ? "open" : "closed") === p.status),
  );
}
function diagnosisPanel(p) {
  const rows = incidentSelection(p);
  const start = p.page * logPageSize;
  const stamp = (t) => date(t) + " " + fmt(t);
  const option = (value, label, current) =>
    '<option value="' +
    esc(value) +
    '"' +
    (value === current ? " selected" : "") +
    ">" +
    esc(label) +
    "</option>";
  const sources = [...new Set(p.rows.map(incidentSource))].sort();
  const filters =
    '<div class="logFilters"><label>Quelle<select data-log-filter="source">' +
    option("", "Alle Quellen", p.source) +
    sources
      .map((x) => option(x, x === "IRIS" ? "DB IRIS" : x, p.source))
      .join("") +
    '</select></label><label>Status<select data-log-filter="status">' +
    option("", "Alle", p.status) +
    option("open", "Offen", p.status) +
    option("closed", "Behoben", p.status) +
    "</select></label></div>";
  const body = rows
    .slice(start, start + logPageSize)
    .map((x) => {
      const metrics = [
        Number.isInteger(x.httpStatus) ? "HTTP " + x.httpStatus : "",
        Number.isInteger(x.durationMs)
          ? "Letzter Abruf: " + x.durationMs + " ms"
          : "",
      ].filter(Boolean);
      return (
        '<div class="incident"><b>' +
        esc(x.key.split("/").join(" · ")) +
        "</b><br>" +
        esc(x.error) +
        " × " +
        esc(x.count) +
        (metrics.length ? " · " + metrics.join(" · ") : "") +
        "<br><small>Erstmals " +
        stamp(x.start) +
        " · Zuletzt " +
        stamp(x.last) +
        "</small><br>" +
        (x.end == null
          ? '<b class="warn">Offen</b>'
          : "Behoben " + stamp(x.end)) +
        "</div>"
      );
    })
    .join("");
  const navigation =
    '<div class="flex">' +
    (start ? btn("logprev", "Zurück") : "") +
    '<span role="status">' +
    (rows.length
      ? start +
        1 +
        "–" +
        Math.min(start + logPageSize, rows.length) +
        " von " +
        rows.length
      : "0 Treffer") +
    "</span>" +
    (start + logPageSize < rows.length ? btn("lognext", "Weiter") : "") +
    "</div>";
  return (
    "<h2>Diagnose</h2><small>30 Tage seit dem letzten Auftreten · maximal 5.000 Vorfälle</small>" +
    filters +
    navigation +
    btn("export", "Treffer exportieren (" + rows.length + ")") +
    (body ||
      (p.rows.length
        ? "<p>Keine passenden Vorfälle</p>"
        : "<p>Keine Vorfälle</p>"))
  );
}
/** Shared implementation for the connections view and the settings-only view. */
class OepvPlaner extends HTMLElement {
  constructor() {
    super();
    this.root = this.attachShadow({ mode: "open" });
    this.states = {};
    this.open = null;
    this.root.addEventListener("click", (e) => {
      let b = e.target.closest("button[data-act]");
      if (b)
        this.action(b).catch((e) => {
          this.msg =
            e?.code === "conflict"
              ? "Andere Änderungen vorhanden. Neu laden."
              : "Anfrage fehlgeschlagen. Eingaben und Verbindung prüfen.";
          this.draw();
        });
    });
    this.root.addEventListener("change", (e) => {
      const field = e.target.dataset.logFilter;
      if (this.dialog?.kind !== "log" || !["source", "status"].includes(field))
        return;
      this.dialog[field] = e.target.value;
      this.dialog.page = 0;
      this.draw();
      this.root
        .querySelector('[data-log-filter="' + field + '"]')
        .focus({ preventScroll: true });
    });
    this.root.addEventListener("keydown", (e) => {
      const sheet = this.root.querySelector(".sheet");
      if (!sheet) return;
      if (e.key === "Escape") {
        e.preventDefault();
        this.root
          .querySelector(
            this.msg ? '[data-act="dismiss"]' : '[data-act="close"]',
          )
          ?.click();
      } else if (e.key === "Enter" && ["query", "term"].includes(e.target.id)) {
        e.preventDefault();
        sheet.querySelector('[data-act="find"]')?.click();
      } else if (e.key === "Tab") {
        const controls = [
          ...sheet.querySelectorAll(
            "button:enabled,input:enabled,select:enabled,textarea:enabled",
          ),
        ];
        const first = controls[0],
          last = controls[controls.length - 1];
        if (
          !sheet.contains(e.target) ||
          (e.shiftKey ? e.target === first : e.target === last)
        ) {
          e.preventDefault();
          (e.shiftKey ? last : first)?.focus();
        }
      }
    });
    this.visible = () => {
      if (!document.hidden && this.isConnected && this.intersecting)
        this.start();
      else if (document.hidden || !this.isConnected) this.active = false;
    };
    try {
      this.grid = localStorage.getItem("oepv_planer.layout") === "grid";
    } catch {}
  }
  setConfig(config) {
    this.config = config;
  }
  getCardSize() {
    return 11;
  }
  set hass(h) {
    let changed = this.h && this.h.connection !== h.connection;
    this.h = h;
    if (changed) {
      this.active = false;
      this.cfg = null;
      this.states = {};
      this.dialog = null;
      this.open = null;
    }
    if (this.isConnected) this.visible();
  }
  connectedCallback() {
    document.addEventListener("visibilitychange", this.visible);
    this.observer = new IntersectionObserver(([e]) => {
      this.intersecting = e.isIntersecting;
      this.visible();
    });
    this.observer.observe(this);
    this.timer = setInterval(() => {
      if (this.active && !this.dialog) this.draw(true);
    }, 15000);
    this.draw();
  }
  disconnectedCallback() {
    clearInterval(this.timer);
    this.observer?.disconnect();
    document.removeEventListener("visibilitychange", this.visible);
    this.active = false;
    this.intersecting = false;
    this.states = {};
    this.open = null;
    this.dialog = null;
    this.cfg = null;
  }
  call(op, data = {}) {
    return this.h.callWS({ type: "oepv_planer/request", op, ...data });
  }
  // Load permissions first. Never start a route request from the settings view.
  async start() {
    if (this.active || !this.h) return;
    this.active = true;
    try {
      let cfg = await this.call("load");
      if (!this.active) return;
      if (
        this.cfg?.revision !== cfg.revision ||
        this.cfg?.readOnly !== cfg.readOnly ||
        this.cfg?.plannerAdmin !== cfg.plannerAdmin
      ) {
        this.states = {};
        this.dialog = null;
        this.open = null;
      }
      this.cfg = cfg;
      this.msg = "";
      if (!this.dialog) this.draw();
      if (cfg.paused || this.config?.einstellungen) return;
      await Promise.all(
        cfg.routes.map((r) => (this.state(r).when ? null : this.request(r))),
      );
    } catch {
      this.cfg = null;
      this.states = {};
      this.dialog = null;
      this.msg =
        "OEPV-Planer nicht erreichbar. Integration und Berechtigung prüfen.";
      this.draw();
    }
  }
  state(r) {
    return (this.states[r.id] ??= {});
  }
  async request(r, force = false) {
    if (this.cfg?.paused || this.config?.einstellungen) return;
    let s = this.state(r);
    if (!r.a || !r.b) return;
    // Reversing a journey can race an earlier response. Only the newest token wins.
    let token = (s.token = Symbol());
    s.busy = true;
    s.altToken = null;
    s.alt = null;
    if (!this.dialog) this.draw();
    try {
      let result = await this.call("route", {
        slot: r.id,
        revision: this.cfg.revision,
        reverse: !!s.rev,
        force,
        ...(s.when ? { when: s.when } : {}),
        arrive: !!s.arrive,
      });
      if (s.token === token) {
        syncClock(result);
        s.data = result;
      }
    } catch (e) {
      if (s.token === token)
        s.data = {
          options: [],
          notes: [],
          error:
            e?.code === "conflict"
              ? "Konfiguration geändert. Neu laden."
              : s.when && ["invalid_format", "invalid"].includes(e?.code)
                ? "Eingaben prüfen. Die Wunschzeit muss auch bei der Zeitumstellung eindeutig sein."
                : "Verbindung fehlgeschlagen.",
        };
    } finally {
      if (s.token === token) {
        s.busy = false;
        if (!this.dialog) this.draw();
      }
    }
  }
  row(r) {
    let s = this.state(r),
      d = s.data,
      j = d?.options || [],
      expanded = this.open === r.id,
      age = now() - liveStamp(d),
      stale = age >= 300 || !!d?.error;
    s.railMarkup = approach((expanded && j[s.which]) || j[0], stale);
    let [a, b] = s.rev ? [r.b, r.a] : [r.a, r.b];
    return (
      '<article data-slot="' +
      r.id +
      '" class="' +
      (expanded ? "expanded " : "") +
      (d?.error ? "error" : "") +
      '"><div class="head"><div class="flex"><h2>' +
      esc(r.name) +
      "</h2>" +
      btn("swap", "⇄") +
      (this.cfg.readOnly ? "" : btn("edit", "⋯")) +
      (this.cfg.readOnly
        ? '</div><div class="plain">'
        : '</div><button class="plain" data-act="edit">') +
      esc(a?.label || "Start wählen") +
      " → " +
      esc(b?.label || "Ziel wählen") +
      (this.cfg.readOnly ? "</div><div>" : "</button><div>") +
      btn(
        "when",
        s.when
          ? (s.arrive ? "Ankunft " : "Abfahrt ") + s.when.replace("T", " ")
          : "Zeit wählen",
        !!s.when,
      ) +
      (s.when ? btn("reset", "Abfahrt ab jetzt") : "") +
      "</div></div><div>" +
      (s.busy ? "<small>Suche läuft …</small>" : "") +
      (d?.error ? '<p class="warn">' + esc(d.error) + "</p>" : "") +
      j.map((v, n) => compact(v, n, stale)).join("") +
      (d && !d.error && j.length < 2
        ? "<small>" +
          (j.length ? "Keine zweite Fahrt" : "Keine passende Fahrt") +
          "</small>"
        : "") +
      (d?.notes?.length
        ? '<details><summary class="warn">' +
          esc(d.notes[0]) +
          (d.notes.length > 1 ? " (+" + (d.notes.length - 1) + ")" : "") +
          "</summary>" +
          d.notes.slice(1).map(esc).join("<br>") +
          "</details>"
        : "") +
      '</div><div class="side">' +
      s.railMarkup +
      '<div class="flex">' +
      (j.length
        ? btn("details", expanded ? "Schließen" : "Details") +
          (j.length > 1 ? btn("compare", "Vergleichen") : "")
        : "") +
      '</div><small class="' +
      (age >= 120 ? "warn" : "") +
      '">' +
      (d?.stamp
        ? "Stand " +
          fmt(liveStamp(d)) +
          (age >= 120 ? " · " + Math.floor(age / 60) + " min alt" : "")
        : "") +
      (d?.missing?.length ? " · fehlt: " + esc(d.missing.join(", ")) : "") +
      "</small></div>" +
      (expanded && j.length
        ? '<div class="full"><div class="flex">' +
          btn("schema", "Schema", s.map === "schema") +
          btn("osm", "OpenStreetMap ↗", s.map === "osm") +
          (this.cfg.readOnly ? "" : btn("up", "↑") + btn("down", "↓")) +
          "</div>" +
          "<small>OpenStreetMap erhält beim Öffnen Zielkoordinaten und Kartenausschnitt.</small>" +
          (d?.stamps
            ? "<p><small>Abrufzeiten · " +
              Object.entries({
                plan: "Verbindung",
                trip: "Zulauf",
                positions: "bahn.jetzt",
                board: "Tafel",
                iris: "IRIS",
                iris_plan: "IRIS-Sollplan",
              })
                .filter(([k]) => d.stamps[k])
                .map(
                  ([k, label]) =>
                    label +
                    " " +
                    time(d.stamps[k]) +
                    (k !== "iris_plan" && now() - d.stamps[k] >= 300
                      ? " (veraltet)"
                      : ""),
                )
                .join(" · ") +
              "</small></p>"
            : "") +
          (s.map ? mapView(j[s.which] || j[0], s.map === "osm", stale) : "") +
          '<div class="compare">' +
          j
            .map((v, n) =>
              s.compare || n === (s.which < j.length ? s.which : 0)
                ? detail(v, n, stale, !this.cfg.readOnly)
                : "",
            )
            .join("") +
          "</div>" +
          (s.alt
            ? '<div class="alternatives"><h3>Alternative ab Umstieg</h3>' +
              (s.alt.options?.length
                ? s.alt.options
                    .map((v, n) =>
                      detail(
                        v,
                        n,
                        !!s.alt.error || now() - liveStamp(s.alt) >= 300,
                        false,
                      ),
                    )
                    .join("")
                : esc(s.alt.error || "Keine Alternative")) +
              "</div>"
            : "") +
          "</div>"
        : "") +
      "</article>"
    );
  }
  panel() {
    let p = this.dialog,
      r = p.r;
    if (p.kind === "accounts") {
      const options = [
        ["none", "Kein Zugriff"],
        ["view", "Nur Anzeige"],
        ["edit", "Bearbeiten"],
        ["admin", "Administrator"],
      ];
      return (
        "<h2>Benutzerverwaltung</h2><p>Diese Rechte gelten für den OEPV-Planer auf allen Dashboards. Nur Home-Assistant-Administratoren können sie vergeben.</p>" +
        '<div class="people">' +
        p.people
          .map((u, index) => {
            const label =
              esc(u.name) +
              (p.people.some((v) => v !== u && v.name === u.name)
                ? " · " + esc(u.id.slice(-6))
                : "");
            return (
              "<label><b>" +
              label +
              "</b>" +
              (u.fixed
                ? "<small>" +
                  (!u.active ? "Konto inaktiv" : "HA-Administrator · fest") +
                  (u.revocable
                    ? '<input type="checkbox" data-revoke="' +
                      index +
                      '"> Freigabe entziehen'
                    : "") +
                  "</small>"
                : '<select data-account="' +
                  index +
                  '">' +
                  options
                    .map(
                      ([value, name]) =>
                        '<option value="' +
                        value +
                        '"' +
                        (value === u.role ? " selected" : "") +
                        ">" +
                        name +
                        "</option>",
                    )
                    .join("") +
                  "</select>") +
              "</label>"
            );
          })
          .join("") +
        "</div><p><b>Nur Anzeige</b> · Abfahrten und gespeicherte Verbindungen ansehen.</p><p><b>Bearbeiten</b> · Zusätzlich gemeinsame Strecken und Favoriten ändern.</p><p><b>Administrator</b> · Zusätzlich Monitor, Live-Pause, IRIS, Diagnose und Statistik verwalten. Keine zusätzlichen Home-Assistant-Rechte.</p>" +
        (p.orphanCount
          ? "<p>Freigaben gelöschter Konten werden beim Speichern entfernt: " +
            p.orphanCount +
            "</p>"
          : "") +
        btn("applyroles", "Berechtigungen speichern", true)
      );
    }
    if (p.kind === "settings" && this.cfg.readOnly)
      return (
        "<h2>Einstellungen</h2><p>Du hast Leserechte. Änderungen sind für dein Konto gesperrt.</p>" +
        btn("reload", "Neu laden")
      );
    if (p.kind === "settings")
      return (
        "<h2>Einstellungen</h2>" +
        (this.cfg.monitor
          ? '<div class="flex">' +
            pauseButton(this.cfg) +
            btn("monitor", "Abfahrtsmonitor") +
            btn("usage", "Abrufstatistik") +
            (this.h?.user?.is_admin
              ? btn("accounts", "Benutzerverwaltung")
              : "") +
            "</div><p>" +
            (this.cfg.paused
              ? "Live-Abrufe sind für alle Geräte pausiert."
              : "Live-Abrufe sind aktiv.") +
            "</p>"
          : "") +
        "<h3>Verbindungen</h3>" +
        this.cfg.routes
          .map(
            (x) =>
              '<div class="flex" data-slot="' +
              x.id +
              '">' +
              btn("edit", x.name) +
              btn("up", "↑") +
              btn("down", "↓") +
              "</div>",
          )
          .join("") +
        "<h3>Favoriten</h3>" +
        this.cfg.favorites
          .map(
            (x, i) =>
              "<div>" +
              esc(x.label) +
              " " +
              btn("remove:" + i, "Entfernen") +
              "</div>",
          )
          .join("") +
        "<p>Beim Bearbeiten per Stern hinzufügen. Maximal fünf.</p>" +
        ((!this.h?.user?.is_admin && !this.cfg.plannerAdmin) ||
        !this.cfg.stations
          ? ""
          : "<h3>Störungsgründe</h3><p>IRIS direkt übermittelt Bahnhof und Zeitfenster an DB. Nutzungsfrage offen.</p>" +
            btn(
              "iris",
              this.cfg.iris ? "IRIS deaktivieren" : "IRIS aktivieren",
              this.cfg.iris,
            ) +
            " " +
            btn("stations", "IRIS-Bahnhöfe") +
            " " +
            btn(
              "positions",
              this.cfg.positions
                ? "bahn.jetzt deaktivieren"
                : "bahn.jetzt aktivieren",
              this.cfg.positions,
            ) +
            "<small>Bei geeigneten Fahrten allgemeine Zugpositionen abrufen. Der Dienst erhält IP-Adresse und Programmkennung. Messzeit unbekannt.</small>" +
            " " +
            btn("log", "Diagnose") +
            " " +
            (this.cfg.monitor
              ? ""
              : btn("usage", "Abrufstatistik") + " " + pauseButton(this.cfg))) +
        " " +
        btn("reload", "Neu laden")
      );
    if (p.kind === "usage") return usagePanel(p.data, p.period);
    if (p.kind === "monitor")
      return OepvBoard.prototype.form.call({ panel: p });
    if (p.kind === "stations")
      return (
        '<h2>IRIS-Bahnhöfe</h2><p>Die automatische Suche übermittelt bei aktivem IRIS den Namen des Einstiegsbahnhofs an die DB. Bei mehreren Treffern bleibt die Zuordnung offen. Manuelle Einträge haben Vorrang.</p><p>Eine Zeile pro Ausnahme. Transitous-Kennung, Leerzeichen und siebenstellige EVA-Nummer.</p><textarea id="stations" rows="8" style="width:100%">' +
        esc(
          Object.entries(this.cfg.stations)
            .map((x) => x.join(" "))
            .join("\n"),
        ) +
        "</textarea>" +
        btn("savestations", "Zuordnung speichern")
      );
    if (p.kind === "log") return diagnosisPanel(p);
    if (p.kind === "when")
      return (
        '<h2>Einmalige Suche</h2><select id="mode"><option>Abfahrt</option><option>Ankunft</option></select> <input type="datetime-local" id="when" value="' +
        iso(now()) +
        '"> ' +
        btn("go", "Suchen", true)
      );
    return (
      '<h2>Strecke bearbeiten</h2><label>Name <input id="name" maxlength="80" value="' +
      esc(r.name) +
      '"></label>' +
      ["a", "b"]
        .map(
          (k) =>
            '<div class="flex">' +
            (k === "a" ? "Start" : "Ziel") +
            " " +
            btn("field:" + k, r[k]?.label || "Wählen", p.field === k) +
            (r[k] ? btn("star:" + k, "☆") + btn("clear:" + k, "×") : "") +
            "</div>" +
            (p.field === k
              ? '<div class="picker"><div class="flex"><input type="search" placeholder="Ort, Adresse oder Bahnhof" id="query" value="' +
                esc(p.query) +
                '">' +
                btn("find", "Suchen") +
                '</div><small>Auswahl prüfen, bei Adressen auch die Hausnummer.</small><div class="flex">' +
                (p.results || p.draft.favorites)
                  .map((x, i) => btn("pick:" + i, x.label + " · " + x.tag))
                  .join("") +
                "</div>" +
                (p.results?.length === 0 ? "Keine Treffer" : "") +
                "</div>"
              : ""),
        )
        .join("") +
      '<label><input id="local" type="checkbox" ' +
      (r.local ? "checked" : "") +
      "> Nur Nahverkehr</label><p>Die Suche übermittelt die Eingabe an Transitous. Speichern übernimmt das ausgewählte Ergebnis.</p>" +
      btn("save", "Speichern und suchen", true)
    );
  }
  // Refresh relative times and marker age locally, without polling providers.
  tick() {
    const at = now();
    const header = this.root.querySelector("header small");
    if (!header || !this.cfg) return;
    if (date(at) !== date(this.rendered)) return this.draw(false, true);
    const update = (el, text) => {
      if (el && el.textContent !== text) el.textContent = text;
    };
    update(header, date(at) + " · " + fmt(at) + " Uhr");
    for (const row of this.root.querySelectorAll("article")) {
      const state = this.states[row.dataset.slot],
        d = state?.data;
      if (!d) continue;
      const stamp = liveStamp(d),
        age = at - stamp;
      if (
        [d, state.alt].some(
          (v) =>
            v?.stamp &&
            this.rendered - liveStamp(v) < 300 &&
            at - liveStamp(v) >= 300,
        )
      )
        return this.draw(false, true);
      const stale = age >= 300 || !!d.error;
      row.querySelectorAll(".trip .countdown").forEach((el, i) => {
        if (d.options[i]) update(el, countdown(d.options[i], stale));
      });
      const side = row.querySelector(".side");
      const status = side.querySelector("small:last-child");
      status.classList.toggle("warn", age >= 120);
      update(
        status,
        (stamp
          ? "Stand " +
            fmt(stamp) +
            (age >= 120 ? " · " + Math.floor(age / 60) + " min alt" : "")
          : "") +
          (d.missing?.length ? " · fehlt: " + d.missing.join(", ") : ""),
      );
      const journey =
        (row.classList.contains("expanded") && d.options[state.which]) ||
        d.options[0];
      if (journey?.legs.some((l) => l.before?.length)) {
        const markup = approach(journey, stale);
        if (markup === state.railMarkup) continue;
        const template = document.createElement("template");
        template.innerHTML = markup;
        for (const current of row.querySelectorAll(".approach")) {
          if (current && template.content.firstElementChild) {
            current.replaceWith(template.content.cloneNode(true));
          }
          state.railMarkup = markup;
        }
      }
    }
  }
  draw(tick = false, preserveMap = false) {
    if (tick) {
      if (!this.dialog) this.tick();
      return;
    }
    this.rendered = now();
    if (
      !tick &&
      this.dialog?.kind === "edit" &&
      this.root.querySelector("#name") &&
      this.lastPanel === this.dialog
    ) {
      let p = this.dialog;
      p.r.name = this.root.querySelector("#name").value;
      p.r.local = this.root.querySelector("#local").checked;
      if (this.root.querySelector("#query") && p.query !== "" && p.field)
        p.query = this.root.querySelector("#query").value;
    }
    const entering = this.dialog && !this.lastPanel;
    if (entering)
      this.returnFocus = {
        act: this.root.activeElement?.dataset.act,
        slot: this.root.activeElement?.closest("[data-slot]")?.dataset.slot,
      };
    const leaving = !this.dialog && this.lastPanel;
    this.lastPanel = this.dialog;
    let keep = [...this.root.querySelectorAll("details")].map((x) => x.open);
    let scroll = this.root.querySelector(".sheet")?.scrollTop || 0;
    let focus = this.root.activeElement?.dataset.act,
      fs = this.root.activeElement?.closest("[data-slot]")?.dataset.slot;
    let header =
      "<header><div><h1>OEPV-Planer</h1><small>" +
      date(now()) +
      " · " +
      fmt(now()) +
      ' Uhr</small></div><div class="flex">' +
      btn("layout", this.grid ? "Zeilen" : "2 × 2") +
      (this.cfg?.paused
        ? "<b>Live-Abrufe pausiert</b>"
        : btn("refresh", "Aktualisieren", true)) +
      (this.config?.zentral ? "" : btn("settings", "Einstellungen")) +
      "</div></header>";
    let html =
      "<style>" +
      css +
      "</style><main>" +
      (this.cfg
        ? this.config?.einstellungen
          ? '<ha-card style="display:block;max-width:780px;padding:20px;margin:auto">' +
            OepvPlaner.prototype.panel.call({
              dialog: { kind: "settings" },
              cfg: this.cfg,
              h: this.h,
            }) +
            "</ha-card>"
          : header +
            '<div class="board ' +
            (this.grid ? "grid" : "") +
            '">' +
            this.cfg.routes.map((r) => this.row(r)).join("") +
            "</div>"
        : btn("reload", "OEPV-Planer laden")) +
      '<footer><a href="https://transitous.org/sources/" target="_blank" rel="noopener">Fahrplandaten · Transitous</a> · <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap-Mitwirkende</a>' +
      (this.cfg?.iris ? " · DB IRIS" : "") +
      (this.cfg?.positions
        ? ' · <a href="https://bahn.jetzt/" target="_blank" rel="noopener noreferrer">Zugpositionen · bahn.jetzt</a>'
        : "") +
      "</footer></main>" +
      (this.dialog
        ? '<div class="shade"><div class="sheet" role="dialog" aria-modal="true">' +
          btn("close", "Schließen") +
          this.panel() +
          "</div></div>"
        : "") +
      (this.msg
        ? '<div role="alert">' +
          esc(this.msg) +
          " " +
          btn("dismiss", "OK") +
          "</div>"
        : "");
    if (preserveMap && this.root.querySelector("iframe")) {
      const template = document.createElement("template");
      template.innerHTML = html;
      for (let sel of [
        "header small",
        ".side",
        ".head + div",
        ".compare",
        ".full>p",
        ".alternatives",
      ]) {
        let old = this.root.querySelectorAll(sel);
        template.content.querySelectorAll(sel).forEach((el, i) => {
          if (old[i]) old[i].replaceWith(el);
        });
      }
    } else this.root.innerHTML = html;
    this.root
      .querySelectorAll("details")
      .forEach((x, i) => (x.open = !!keep[i]));
    if (this.dialog) this.root.querySelector(".sheet").scrollTop = scroll;
    if (leaving) {
      focus = this.returnFocus?.act;
      fs = this.returnFocus?.slot;
    }
    if (this.dialog) {
      const panel = this.root.querySelector(".sheet");
      const target = [...panel.querySelectorAll("button")].find(
        (x) => x.dataset.act === focus,
      );
      (
        target || panel.querySelector("#query,input,select,textarea,button")
      )?.focus({ preventScroll: true });
      return;
    }
    if (focus)
      [...this.root.querySelectorAll("button")]
        .find(
          (x) =>
            x.dataset.act === focus &&
            x.closest("[data-slot]")?.dataset.slot === fs,
        )
        ?.focus({ preventScroll: true });
  }
  // The backend checks the revision before replacing shared preferences.
  async save(draft) {
    let { revision, plannerAdmin, ...prefs } = draft;
    this.cfg = await this.call("save", { revision, prefs });
  }
  async action(b) {
    let [a, k, i] = b.dataset.act.split(":"),
      id = b.closest("[data-slot]")?.dataset.slot;
    let r = this.cfg?.routes.find((x) => x.id === id),
      s = r && this.state(r),
      p = this.dialog,
      q = (x) => this.root.querySelector("#" + x);
    this.msg = "";
    if (p?.kind === "edit") {
      p.r.name = q("name").value.trim();
      p.r.local = q("local").checked;
      p.query = q("query")?.value;
    }
    if (a === "dismiss") {
      this.root.querySelector("[role=alert]")?.remove();
      return;
    } else if (a === "reload") {
      this.dialog = null;
      this.active = false;
      return this.start();
    } else if (a === "layout") {
      this.grid = !this.grid;
      try {
        localStorage.setItem("oepv_planer.layout", this.grid ? "grid" : "rows");
      } catch {}
    } else if (a === "refresh")
      return Promise.all(this.cfg.routes.map((x) => this.request(x, true)));
    else if (a === "close") this.dialog = null;
    else if (a === "settings") this.dialog = { kind: "settings" };
    else if (a === "accounts")
      this.dialog = { kind: "accounts", ...(await this.call("accounts")) };
    else if (a === "applyroles" && p?.kind === "accounts") {
      const changes = {};
      for (const field of this.root.querySelectorAll("select[data-account]")) {
        const u = p.people[Number(field.dataset.account)];
        if (!u.fixed && field.value !== u.role) changes[u.id] = field.value;
      }
      for (const field of this.root.querySelectorAll(
        "input[data-revoke]:checked",
      ))
        changes[p.people[Number(field.dataset.revoke)].id] = "none";
      if (!Object.keys(changes).length && !p.orphanCount) {
        this.msg = "Keine Änderungen.";
        this.draw();
        return;
      }
      this.dialog = {
        kind: "accounts",
        ...(await this.call("set_roles", { revision: p.revision, changes })),
      };
      this.msg = "Berechtigungen gespeichert.";
    } else if (a === "monitor")
      this.dialog = { kind: "monitor", cfg: copySettings(this.cfg) };
    else if (p?.kind === "monitor") {
      if (a === "edit") {
        p.searchToken = null;
        p.edit = Number(k);
        p.term = "";
        p.options = null;
      }
      if (a === "find" && !(await findStation(this, p))) return;
      if (a === "pick") {
        const { label, ref } = p.options[k];
        p.cfg.monitor[p.edit] = { label, ref };
        delete p.edit;
      }
      if (a === "save") {
        if (!completeMonitor(p.cfg.monitor))
          this.msg = "Drei verschiedene Bahnhöfe auswählen.";
        else {
          await this.save(p.cfg);
          this.dialog = null;
          this.msg = "Bahnhöfe gespeichert.";
        }
      }
    } else if (a === "pause") {
      await this.save({ ...this.cfg, paused: !this.cfg.paused });
      this.states = {};
      this.open = null;
      this.dialog = null;
      if (!this.cfg.paused) {
        this.active = false;
        return this.start();
      }
    } else if (a === "usage")
      this.dialog = {
        kind: "usage",
        data: await this.call("usage"),
        period: 0,
      };
    else if (a === "period") p.period = Number(k);
    else if (a === "stations") this.dialog = { kind: "stations" };
    else if (a === "savestations") {
      let draft = copySettings(this.cfg);
      draft.stations = {};
      for (let row of q("stations")
        .value.split("\n")
        .filter((x) => x.trim())) {
        let m = row.trim().match(/^([a-zA-Z0-9_:-]+)\s+(\d{7})$/);
        if (!m || m[1] in draft.stations) {
          this.msg = "Ungültige oder doppelte Zeile.";
          this.draw();
          return;
        }
        draft.stations[m[1]] = m[2];
      }
      await this.save(draft);
      this.dialog = this.config?.einstellungen ? null : { kind: "settings" };
      this.states = {};
      this.open = null;
      this.msg = "Gespeichert. Zum Abruf Aktualisieren wählen.";
    } else if (a === "log")
      this.dialog = {
        kind: "log",
        rows: (await this.call("log"))
          .slice()
          .reverse()
          .sort((x, y) => y.last - x.last),
        source: "",
        status: "",
        page: 0,
      };
    else if ((a === "logprev" || a === "lognext") && p?.kind === "log") {
      p.page += a === "lognext" ? 1 : -1;
      this.root.querySelector(".sheet").scrollTop = 0;
    } else if (a === "export" && p?.kind === "log") {
      let link = document.createElement("a");
      link.download = "oepv-planer-diagnose.json";
      link.href = URL.createObjectURL(
        new Blob([JSON.stringify(incidentSelection(p), null, 2)], {
          type: "application/json",
        }),
      );
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } else if (["up", "down", "iris", "positions", "remove"].includes(a)) {
      let copy = copySettings(this.cfg);
      if (a === "iris" || a === "positions") copy[a] = !copy[a];
      else if (a === "remove") copy.favorites.splice(+k, 1);
      else {
        let n = copy.routes.findIndex((x) => x.id === id),
          m = n + (a === "up" ? -1 : 1);
        if (!copy.routes[m]) return;
        [copy.routes[n], copy.routes[m]] = [copy.routes[m], copy.routes[n]];
      }
      await this.save(copy);
      if (a === "iris" || a === "positions") {
        this.states = {};
        this.open = null;
        this.msg = "Änderung gespeichert. Zum Abruf Aktualisieren wählen.";
      }
    } else if (a === "edit") {
      let draft = copySettings(this.cfg);
      this.dialog = {
        kind: "edit",
        draft,
        r: draft.routes.find((x) => x.id === id),
        field: r.a ? "b" : "a",
      };
    } else if (a === "field") {
      p.field = k;
      p.results = null;
      p.query = "";
    } else if (a === "star") {
      let fav = p.draft.favorites;
      if (fav.length >= 5) this.msg = "Fünf Favoriten belegt.";
      else if (!fav.some((x) => x.ref === p.r[k].ref)) fav.push(p.r[k]);
    } else if (a === "clear") {
      p.r[k] = null;
      p.field = k;
      p.query = "";
      p.results = null;
    } else if (a === "find") {
      if (!p.query?.trim()) return;
      let field = p.field,
        res = await this.call("search", { text: p.query.trim() });
      if (
        p !== this.dialog ||
        p.field !== field ||
        p.query !== q("query")?.value
      )
        return;
      p.results = res;
    } else if (a === "pick") {
      p.r[p.field] = (p.results || p.draft.favorites)[+k];
      p.field = p.field === "a" ? "b" : "";
      p.results = null;
      p.query = "";
    } else if (a === "save") {
      if (!p.r.name || (p.field && p.query?.trim())) {
        this.msg = "Name und Auswahl prüfen.";
      } else {
        await this.save(p.draft);
        this.dialog = null;
        this.states[p.r.id] = {};
        this.open = null;
        await this.request(p.r);
      }
    } else if (a === "when") {
      this.dialog = { kind: "when", r };
    } else if (a === "go") {
      let val = q("when").value;
      if (!val) return;
      let st = this.state(p.r);
      st.when = val;
      st.arrive = q("mode").selectedIndex === 1;
      st.data = null;
      this.dialog = null;
      await this.request(p.r);
    } else if (a === "reset" || a === "swap") {
      this.states[id] = { rev: a === "swap" ? !s.rev : s.rev };
      await this.request(r);
    } else if (a === "schema" || a === "osm") s.map = s.map === a ? null : a;
    else if (a === "alt") {
      let c = s.data.options[k].changes[i];
      const token = (s.altToken = Symbol());
      s.alt = { error: "Suche läuft …" };
      this.draw();
      let res;
      try {
        res = await this.call("route", {
          slot: id,
          revision: this.cfg.revision,
          reverse: !!s.rev,
          alternative: c.at.id,
          when: Math.max(now(), c.time),
          force: true,
        });
      } catch {
        res = {
          error:
            "Alternative konnte nicht geladen werden. Bitte erneut versuchen.",
        };
      }
      if (this.states[id] !== s || s.altToken !== token) return;
      syncClock(res);
      s.alt = res;
      if (this.dialog) return;
    } else {
      let close = a === "details" && this.open === id;
      this.open = close ? null : id;
      s.which = +(k || 0);
      s.compare = a === "compare" || (a === "trip" && k === "1");
      s.map = close ? null : "schema";
      s.altToken = null;
      s.alt = null;
    }
    this.draw();
  }
}
const css = `
.logFilters{display:flex;flex-wrap:wrap;gap:12px}.logFilters label{flex:1;min-width:120px}.logFilters select{width:100%;display:block;margin-top:4px}.incident{padding:10px 0;border-top:1px solid var(--divider-color,#aaa5);overflow-wrap:anywhere;line-height:1.55}.incident small{color:var(--secondary-text-color,inherit)}
.people label{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap;border-bottom:1px solid var(--divider-color,#aaa5);padding:10px 0}.people b{overflow-wrap:anywhere;min-width:0}.people select{min-width:155px}
:host{display:block;color:var(--primary-text-color,#153246);--bg:var(--ha-card-background,var(--card-background-color,#fff));--line:var(--divider-color,#d7e3e7);--muted:var(--secondary-text-color,#476175);--acc:var(--primary-color,#00776e);font:15px/1.38 var(--primary-font-family,system-ui);font-variant-numeric:tabular-nums;container-type:inline-size}
*{box-sizing:border-box}main{max-width:1480px;padding:8px 1.5%;margin:auto}header,.flex{display:flex;align-items:center;gap:7px;flex-wrap:wrap}header{justify-content:space-between;margin-bottom:12px}
h1,h2,h3,p{margin:0}h1{font-size:26px;letter-spacing:-.7px}h2{font-size:18px;margin-right:auto}h3{margin:12px 0;font-size:17px}
small,footer,summary,s{color:var(--muted);font-size:13px}a{color:inherit}button,input,select{background:var(--bg);color:inherit;border:1px solid var(--line);border-radius:9px;font:inherit;min-height:38px;max-width:100%;padding:6px 10px;cursor:pointer}button{font-weight:550}button:hover,button:focus-visible{outline:2px solid var(--acc)}.on{background:var(--acc);color:var(--text-primary-color,#fff)}
.board,.compare{display:grid;gap:9px;align-items:start}.grid,.compare{grid-template-columns:repeat(2,minmax(0,1fr))}article,.sheet{border-radius:14px;border:1px solid var(--line);background:var(--bg);padding:12px;overflow-wrap:anywhere;min-width:0}article{display:grid;grid-template-columns:23% minmax(0,1fr) 24%;gap:14px;align-items:start;border-left:4px solid var(--acc)}.grid article:not(.expanded){display:block}.full,.expanded{grid-column:1/-1}.full{padding-top:10px;border-top:1px solid var(--line);animation:open .18s ease-out}@keyframes open{from{opacity:.3;transform:translateY(-3px)}}@media(prefers-reduced-motion:reduce){.full{animation:none}}
.plain,.trip{padding:3px 0;border:none;text-align:left;display:block;width:100%;min-height:34px}.plain{color:var(--muted);font-size:14px}.time{font-size:22px;font-weight:650}.minor .time{font-size:16px}.minor{border-top:1px solid var(--line);border-radius:0;margin-top:5px}.tag{display:inline-block;background:color-mix(in srgb,var(--acc) 14%,transparent);padding:2px 6px;border-radius:6px;font-size:13px}
.warn,.error{color:var(--error-color,#b74421)}.leg{border-left:3px solid var(--acc);padding:5px 13px;margin:6px 0}.side{border-left:1px solid var(--line);padding-left:12px}.side .flex{margin:6px 0}.rail,.ridePath{font-size:13px;margin:6px 0;padding:0;list-style:none;min-width:0}
.rail li,.ridePath li{display:flex;align-items:flex-start;position:relative;gap:6px;padding:2px 0 3px 28px;line-height:19px;min-height:24px}
.rail li:not(:last-child)::before,.ridePath li:not(:last-child)::before{content:"";position:absolute;left:11px;top:11px;height:100%;width:2px;background:var(--acc)}
.rail i,.ridePath i{position:absolute;left:7px;top:6px;width:10px;height:10px;background:var(--bg);border-radius:50%;border:2px solid var(--acc)}
.rail .boarding i,.ridePath li:is(:first-child,:last-child) i{background:var(--acc);box-shadow:0 0 0 2px var(--bg),0 0 0 3px var(--acc)}
.rail .boarding,.ridePath li:is(:first-child,:last-child){font-weight:700}
.rail li>b,.ridePath li>b{color:var(--muted);font-size:11px;margin-left:auto}
.rail strong{position:absolute;left:12px;transform:translate(-50%,calc(11px - 50%));z-index:1;background:var(--bg);border:1px dashed var(--acc);border-radius:50%;width:23px;text-align:center;line-height:21px}
.railStatus{display:block;color:var(--muted);line-height:1.35}
.schema{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px}
.schema>div{border:1px solid var(--line);border-radius:12px;padding:10px 14px;min-width:0}
.schema h3{margin:0 0 6px;font-size:15px}.schema ol{font-size:14px}
article.expanded:has(.schema) .side>.approach{display:none}
.legend{display:flex;flex-wrap:wrap;gap:3px 11px;font-size:12px;line-height:1.5;color:var(--muted)}
.legend span:before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--tone);margin-right:4px}
.confirmed{--tone:#199466}.estimate{--tone:#d28418}.schedule{--tone:#858f9d}.reported{--tone:#3386df}
.rail i.confirmed{background:var(--tone);border-color:var(--tone)}
.rail strong{border:2px solid var(--tone)}.rail strong.estimate{border-style:dashed}.rail strong.schedule{border-style:dotted}
@container(min-width:781px){.grid article:not(.expanded) .side:has(.rail){display:block}}
iframe{width:100%;height:280px;border:0}summary{cursor:pointer;padding:4px 0}footer,.schema{margin:12px 0}
.shade,[role=alert]{position:fixed;inset:0;z-index:1000;background:#001d3059;display:grid;place-items:center}.sheet{width:min(94vw,610px);max-height:85vh;overflow:auto;box-shadow:0 12px 45px #0003}.sheet>*{margin-bottom:12px;display:block}.sheet .flex{display:flex}.sheet>button:first-child{float:right}.picker{padding:12px;border:1px solid var(--line);border-radius:10px;clear:both}.picker input{flex:1}.sheet input[type=checkbox]{vertical-align:middle}.sheet p{font-size:14px}[role=alert]{inset:auto 10% 12%;background:var(--bg);padding:18px;border:2px solid var(--acc);border-radius:12px}
@container(min-width:781px){
.grid article:not(.expanded) :is(.head,.side){display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;column-gap:8px;padding:0;border:0}
.grid article:not(.expanded) .head>.flex{grid-column:1/-1}
.grid article:not(.expanded) .head>div:last-child{max-width:180px}
.grid article:not(.expanded) .side>.flex{grid-column:2;grid-row:1/3}
.grid article:not(.expanded) .side>small{grid-column:1}
.grid article:not(.expanded) .side>small:last-child{grid-column:1/-1}
}
@container(max-width:780px){article,.grid,.compare{display:block}.side{padding:0;border:0}article{margin-bottom:9px}.time{font-size:19px}.rail{margin-top:14px}}
@container(min-width:781px) and (max-width:1100px){article{padding:8px;gap:9px;grid-template-columns:24% minmax(0,1fr) 25%}button{padding:4px 7px}h2{font-size:16px}.time{font-size:18px}.tag,small{font-size:12px}.side{padding-left:7px}}
`;
if (customElements.get("oepv-planer-card"))
  console.warn(
    "OEPV-Planer wurde mehrfach geladen. Alte Dashboard-Ressource /local/oepv-planer-card.js prüfen.",
  );
else customElements.define("oepv-planer-card", OepvPlaner);
function pauseButton(cfg) {
  return btn(
    "pause",
    cfg.paused ? "Live-Abrufe fortsetzen" : "Live-Abrufe pausieren",
    cfg.paused,
  );
}
function usagePanel(data, period) {
  const p = data.periods[period],
    local = (s) => esc(s.split("-").reverse().join("."));
  return (
    "<h2>Abrufstatistik</h2><p>Seit " +
    local(data.since) +
    ' · Europe/Berlin</p><div style="display:flex;flex-wrap:wrap;gap:5px">' +
    data.periods
      .map((x, i) => btn("period:" + i, x.label, i === period))
      .join("") +
    "</div><p>" +
    local(p.start) +
    " – " +
    local(p.end) +
    "</p>" +
    (p.counts
      ? '<table style="width:100%;line-height:1.9"><tbody>' +
        data.apis
          .map(
            (api, i) =>
              "<tr><td>" +
              esc(api) +
              '</td><td style="text-align:right">' +
              p.counts[i] +
              "</td></tr>",
          )
          .join("") +
        '<tr><th style="text-align:left">Gesamt</th><th style="text-align:right">' +
        p.counts.reduce((a, b) => a + b, 0) +
        "</th></tr></tbody></table>"
      : "<p>Für diesen Zeitraum liegen keine Daten vor.</p>") +
    "<p>Gezählt werden externe Abrufversuche des Planers, einschließlich Fehlern. Treffer im Zwischenspeicher zählen nicht.</p>"
  );
}
const boardStyle = `
.row small.ontime{color:var(--success-color,#238341);font-weight:700}
:host{display:block;color:var(--primary-text-color,#193248);font-variant-numeric:tabular-nums;container-type:inline-size;--ink:var(--secondary-text-color,#596875);--edge:var(--divider-color,#d7e0e6);--accent:var(--primary-color,#007dac)}
*{box-sizing:border-box}main{max-width:1180px;margin:auto;padding:12px}ha-card{display:block;padding:18px;border-radius:var(--ha-card-border-radius,16px);background:var(--ha-card-background,var(--card-background-color,#fff));border:1px solid var(--edge);min-width:0}
header,.row,.tools{display:flex;align-items:center;gap:10px}header,.row{justify-content:space-between}header,.tools{flex-wrap:wrap}header{margin-bottom:16px}
h1,h2,p{margin:0}h1{font-size:24px;line-height:1.3}h2{font-size:20px;margin:2px 0 12px}small,footer{font-size:13px;color:var(--ink)}footer{margin-top:12px}a{color:inherit}button,input{font:inherit;background:transparent;border:1px solid var(--edge);color:inherit;min-height:38px;border-radius:10px;padding:7px 12px;max-width:100%}button{cursor:pointer}button:hover,button:focus-visible,input:focus-visible{outline:2px solid var(--accent)}button.on{background:var(--accent);color:var(--text-primary-color,white)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.row{padding:13px 0;border-top:1px solid var(--edge)}.row:last-child{padding-bottom:0}.row>div{min-width:0;overflow-wrap:anywhere}.row>div:last-child{text-align:right}.row small{display:block}.row time{font-weight:650;font-size:21px}.line{background:color-mix(in srgb,var(--accent) 12%,transparent);padding:4px 7px;border-radius:6px;display:inline-block;font-size:14px}.warn{color:var(--error-color,#b74421)}.dest{flex:1}p{margin:10px 0}label{display:block;margin:12px 0}.compact{padding:13px;cursor:pointer}.compact header{margin:0 0 8px}.compact a{text-decoration:none;display:block}.compact h2{font-size:14px;overflow-wrap:anywhere;margin:0 0 5px}.compact .row{padding:5px 0;gap:4px;font-size:13px}.compact .row time{font-size:16px}.compact .row b{overflow-wrap:anywhere;min-width:0}.compact .grid{gap:16px}.compact small{font-size:12px}.compact .row>div{flex-shrink:1;overflow-wrap:anywhere}.compact .row small{font-size:11px}
@container(max-width:720px){main{padding:6px}main .grid{grid-template-columns:1fr}ha-card{padding:13px}h1{font-size:20px}}
@container(max-width:290px){.compact .grid{grid-template-columns:1fr}}
`;
function departureRow(x, compact, stale = false) {
  const delta = x.actual - x.planned;
  const source = {
    PREDICTED: "Prognose",
    OBSERVED: "bestätigt",
    PROPAGATED: "geschätzt",
  }[x.kind];
  // A rounded minute or missing scheduled time must not imply punctuality.
  const ontime =
    !!source && !x.cancelled && !stale && delta === 0 && x.hasPlan !== false;
  const difference =
    (delta > 0 ? "+" : "−") +
    (Math.abs(delta) < 60 ? "<1" : Math.round(Math.abs(delta) / 60)) +
    " min";
  const label = x.cancelled
    ? "Ausfall"
    : x.kind === "INCONSISTENT_RT"
      ? "Zeit unsicher"
      : !source
        ? delta
          ? difference + " · unbestätigt"
          : "laut Fahrplan"
        : (ontime
            ? "+0 · "
            : delta && x.hasPlan !== false
              ? difference + " · "
              : "") + source;
  const changed = x.old && x.track !== x.old;
  const stamp =
    "<time>" +
    fmt(x.actual) +
    "</time>" +
    (date(x.actual) !== date(now())
      ? " <small>" + date(x.actual).slice(0, 6) + "</small>"
      : "");
  const note =
    '<small class="' +
    (ontime
      ? "ontime"
      : delta || x.cancelled || x.kind === "INCONSISTENT_RT"
        ? "warn"
        : "") +
    '">' +
    esc(label) +
    "</small>";
  const line = esc(x.line.replace(/\s*\(\d+\)$/, ""));
  if (compact)
    return (
      '<div class="row"><b>' +
      line +
      "</b><div>" +
      stamp +
      note +
      "</div></div>"
    );
  return (
    '<div class="row"><div>' +
    stamp +
    (delta ? "<small>Soll " + fmt(x.planned) + "</small>" : "") +
    '</div><div class="dest"><b class="line">' +
    line +
    "</b> " +
    esc(x.dest) +
    note +
    '</div><div><b class="' +
    (changed ? "warn" : "") +
    '">' +
    (x.track ? "Gl. " + esc(x.track) : "Gleis offen") +
    "</b><small>" +
    (x.cancelled
      ? ""
      : (changed ? "statt " + esc(x.old) + " · " : "") +
        "in " +
        Math.max(0, Math.ceil((x.actual - now()) / 60)) +
        " min") +
    "</small></div></div>"
  );
}
const compactDefault = "/oepv-planer/abfahrten";
// Accept local dashboard paths and HTTPS links, never embedded credentials.
function compactTarget(href) {
  if (
    typeof href !== "string" ||
    !/^(?:\/(?![\/\\])|https:\/\/[^/])/i.test(href) ||
    /[\s\\\x00-\x1f]/.test(href)
  )
    throw Error("Interner Pfad oder HTTPS-Adresse erforderlich.");
  const url = new URL(href, location.href);
  if (url.username || url.password) throw Error("Keine Zugangsdaten im Link");
  return href;
}
// An empty saved board has no station IDs. A draft can be filled in any order.
// Shared by the settings card and the standalone board. Only the newest
// search in the same dialog, station slot and input may update the choices.
async function findStation(card, panel) {
  const field = card.root.querySelector("#term");
  const term = field.value.trim();
  const slot = panel.edit;
  const token = (panel.searchToken = Symbol());
  const current = () =>
    (card.dialog === panel || card.panel === panel) &&
    panel.edit === slot &&
    panel.searchToken === token &&
    card.root.querySelector("#term")?.value.trim() === term;
  if (term.length < 2) return false;
  panel.term = term;
  try {
    const results = await card.call("search", { text: term });
    if (!current()) return false;
    panel.options = results.filter((x) => x.tag === "Haltestelle");
    return true;
  } catch (error) {
    if (current()) throw error;
    return false;
  }
}

function completeMonitor(stations) {
  return (
    new Set(Array.from(stations, (s) => s?.ref).filter(Boolean)).size === 3
  );
}

/** One departure snapshot feeds both directions and both presentation sizes. */
class OepvBoard extends HTMLElement {
  constructor() {
    super();
    this.root = this.attachShadow({ mode: "open" });
    this.seq = 0;
    this.show = () => {
      if (document.hidden) {
        this.active = false;
        this.seq++;
        return;
      }
      if (this.isConnected && this.h && this.inView && !this.active) {
        this.active = true;
        if (!this.panel) this.refresh();
      }
    };
    this.root.addEventListener("click", (e) => {
      const b = e.target.closest("[data-act]");
      if (b)
        this.action(b.dataset.act).catch(() => {
          this.error =
            "Aktion fehlgeschlagen. Einstellungen neu laden und erneut versuchen.";
          this.draw();
        });
    });
    this.root.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.id === "term") {
        e.preventDefault();
        this.root.querySelector('[data-act="find"]').click();
      }
    });
  }
  setConfig(config) {
    this.config = config;
    this.href = compactTarget(config.ziel || compactDefault);
    this.draw();
  }
  getCardSize() {
    return this.compact ? 5 : 9;
  }
  set hass(h) {
    if (this.h && this.h.connection !== h.connection) {
      this.active = false;
      this.panel = null;
      this.data = null;
      this.seq++;
    }
    this.h = h;
    this.show();
  }
  connectedCallback() {
    this.draw();
    document.addEventListener("visibilitychange", this.show);
    this.observer = new IntersectionObserver(([e]) => {
      this.inView = e.isIntersecting;
      this.show();
    });
    this.observer.observe(this);
    this.timer = setInterval(() => {
      if (this.active && !this.panel && this.data && !this.busy) this.draw();
    }, 30000);
  }
  disconnectedCallback() {
    this.seq++;
    this.observer?.disconnect();
    clearInterval(this.timer);
    document.removeEventListener("visibilitychange", this.show);
    this.inView = this.active = this.busy = false;
    this.panel = null;
    this.data = null;
  }
  call(op, extra = {}) {
    return this.h.callWS({ type: "oepv_planer/request", op, ...extra });
  }
  async refresh() {
    // Ignore results that arrive after the card was hidden or disconnected.
    const id = ++this.seq;
    this.error = "";
    this.busy = true;
    this.draw();
    try {
      const data = await this.call("departures");
      if (id === this.seq) {
        syncClock(data);
        this.data = data;
      }
    } catch {
      if (id === this.seq) this.error = "Abfahrten nicht verfügbar.";
    } finally {
      if (id === this.seq) {
        this.busy = false;
        this.draw();
      }
    }
  }
  async action(act) {
    const [a, k] = act.split(":");
    this.error = "";
    if (a === "refresh") return this.refresh();
    if (a === "settings") {
      this.panel = {
        kind: "settings",
        cfg: copySettings(await this.call("load")),
      };
    }
    if (a === "close") this.panel = null;
    if (a === "pause") {
      const { revision, plannerAdmin, ...prefs } = await this.call("load");
      if (revision !== this.panel.cfg.revision) throw Error("revision");
      prefs.paused = !prefs.paused;
      await this.call("save", { revision, prefs });
      this.panel = null;
      return this.refresh();
    }
    if (a === "usage")
      this.panel = { kind: "usage", period: 0, data: await this.call("usage") };
    if (a === "period") this.panel.period = Number(k);
    if (a === "edit") {
      this.panel.searchToken = null;
      this.panel.edit = Number(k);
      this.panel.options = null;
      this.panel.term = "";
    }
    if (a === "find" && !(await findStation(this, this.panel))) return;
    if (a === "pick") {
      const p = this.panel,
        { label, ref } = p.options[k];
      p.cfg.monitor[p.edit] = { label, ref };
      delete p.edit;
    }
    if (a === "save") {
      const { revision, plannerAdmin, ...prefs } = this.panel.cfg;
      if (!completeMonitor(prefs.monitor)) {
        this.error = "Bitte drei verschiedene Bahnhöfe auswählen.";
        this.draw();
        return;
      }
      await this.call("save", { revision, prefs });
      this.data = null;
      this.panel = null;
      return this.refresh();
    }
    this.draw();
  }
  form() {
    const p = this.panel;
    if (p.kind === "usage") return usagePanel(p.data, p.period);
    return (
      "<h2>Bahnhöfe</h2><p>Der Monitor zeigt nur Schienenverkehr (S-Bahn, Regional- und Fernverkehr). Beide Karten verwenden diese Auswahl. Die Richtung richtet sich nach den Folgehalten.</p>" +
      (p.cfg.paused
        ? "<p>Die Bahnhofssuche ist pausiert. Zuerst die Live-Abrufe fortsetzen.</p>"
        : "") +
      Array.from({ length: 3 }, (_, i) => p.cfg.monitor[i])
        .map(
          (x, i) =>
            "<label>" +
            (i ? "Richtung " + i : "Abfahrt ab") +
            " · " +
            btn("edit:" + i, x?.label || "Bahnhof wählen", p.edit === i) +
            "</label>",
        )
        .join("") +
      (p.edit != null
        ? '<div class="tools"><input id="term" aria-label="Bahnhof" maxlength="120" placeholder="Bahnhof suchen" value="' +
          esc(p.term) +
          '">' +
          btn("find", "Suchen") +
          '</div><p>Die Suche sendet den Begriff an Transitous.</p><div class="tools">' +
          (p.options?.map((x, i) => btn("pick:" + i, x.label)).join("") ?? "") +
          (p.options?.length === 0 ? "Kein Bahnhof gefunden." : "") +
          "</div>"
        : '<div class="tools">' +
          btn("save", "Speichern", true) +
          (p.kind === "monitor"
            ? ""
            : btn("usage", "Abrufstatistik") + pauseButton(p.cfg)) +
          "</div>")
    );
  }
  draw() {
    const d = this.data,
      c = this.compact;
    const empty = d?.stations?.length === 0;
    const content = empty
      ? "<p><b>Abfahrtsmonitor einrichten</b></p><p>Unter Einstellungen → Abfahrtsmonitor einen Abfahrtsbahnhof und zwei Richtungen auswählen.</p>"
      : d
        ? '<div class="grid">' +
          d.groups
            .map((g, i) => {
              const rows = g.filter((x) => x.actual >= now() - 59);
              const html =
                "<small>Richtung</small><h2>" +
                esc(d.stations[i + 1].label) +
                "</h2>" +
                rows
                  .map((x) =>
                    departureRow(
                      x,
                      c,
                      !!this.error || !d.stamp || now() - d.stamp >= 120,
                    ),
                  )
                  .join("") +
                (rows.length < 5
                  ? "<small>" +
                    (rows.length
                      ? "Weniger als fünf Fahrten"
                      : "Keine weitere Abfahrt") +
                    " im Abruf</small>"
                  : "");
              return c
                ? "<section>" + html + "</section>"
                : "<ha-card>" + html + "</ha-card>";
            })
            .join("") +
          "</div>"
        : "";
    const status =
      (d?.paused ? "<p><b>Live-Abrufe pausiert</b></p>" : "") +
      (this.error
        ? '<p role="alert" class="warn">' + esc(this.error) + "</p>"
        : "") +
      (this.busy ? "<small>Lade Abfahrten …</small>" : "");
    const name = esc(d?.stations?.[0]?.label || "Abfahrten");
    const stamp = d?.demo
      ? "<small>Vorschau · Beispieldaten</small>"
      : d?.stamp
        ? '<small class="' +
          (now() - d.stamp >= 120 ? "warn" : "") +
          '">Stand ' +
          time(d.stamp) +
          (now() - d.stamp >= 120 ? " · veraltet" : "") +
          "</small>"
        : "";
    this.root.innerHTML =
      "<style>" +
      boardStyle +
      "</style>" +
      (c
        ? '<ha-card class="compact"><a rel="noreferrer noopener" ' +
          (d?.demo ? "" : 'href="' + esc(this.href) + '"') +
          "><header><b>" +
          name +
          " ↗</b>" +
          stamp +
          "</header>" +
          status +
          (d?.paused ? "" : content) +
          "</a>" +
          '<footer><a href="https://transitous.org/sources/" target="_blank" rel="noreferrer">Fahrplandaten · Transitous</a> · <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap-Mitwirkende</a></footer></ha-card>'
        : "<main><header><div>" +
          (d?.stations?.length ? "<small>Abfahrten ab</small>" : "") +
          "<h1>" +
          name +
          "</h1>" +
          stamp +
          '</div><div class="tools">' +
          (this.panel
            ? btn("close", "Schließen")
            : btn("refresh", "Aktualisieren") +
              ((this.h?.user?.is_admin || d?.canManage) && !this.config?.zentral
                ? btn("settings", "Einstellungen")
                : "")) +
          "</div></header>" +
          status +
          (this.panel
            ? "<ha-card>" + this.form() + "</ha-card>"
            : d?.paused
              ? ""
              : content) +
          '<footer><a href="https://transitous.org/sources/" target="_blank" rel="noreferrer">Fahrplandaten · Transitous</a> · <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap-Mitwirkende</a></footer></main>');
  }
}
class OepvCompact extends OepvBoard {
  static getStubConfig() {
    return { ziel: compactDefault };
  }
  static getConfigElement() {
    return document.createElement("oepv-kompakt-editor");
  }
  async refresh() {
    // HA can nest its preview in several shadow roots. Use fixtures in the picker.
    for (let n = this; n; n = n.parentElement || n.getRootNode()?.host) {
      if (
        /^(?:hui-(?:card-picker|card-preview|card-type-picker|dialog-edit-card|dialog-create-card|card-element-editor|card-picker-card)|ha-card-preview)$/.test(
          n.localName,
        )
      ) {
        const base = Math.floor(now() / 60) * 60;
        this.data = {
          demo: true,
          stations: ["Beispielstadt", "Musterort Nord", "Musterort Süd"].map(
            (label) => ({
              label,
            }),
          ),
          groups: [
            [5, 13, 28, 44, 65],
            [9, 21, 32, 49, 71],
          ].map((times) =>
            times.map((m, i) => ({
              line: i === 1 ? "RE 1" : "S 2",
              planned: base + m * 60,
              actual: base + (m + (i === 2 ? 3 : 0)) * 60,
              kind: "PREDICTED",
            })),
          ),
        };
        this.draw();
        return;
      }
    }
    return super.refresh();
  }
  get compact() {
    return true;
  }
}
/** Emit a Lovelace configuration change only when the target is valid. */
class OepvCompactEditor extends HTMLElement {
  constructor() {
    super();
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML =
      '<style>:host{display:block;color:var(--primary-text-color);padding:4px}label{display:block;font-weight:500;margin:0 0 16px}select,input{box-sizing:border-box;display:block;width:100%;margin-top:7px;min-height:44px;font:inherit;color:inherit;background:var(--card-background-color,Canvas);border:1px solid var(--divider-color,#aaa);border-radius:8px;padding:8px}p{font-size:14px;line-height:1.45;color:var(--secondary-text-color)}[hidden]{display:none}[role=alert]{color:var(--error-color,#b53527)}</style><label>Beim Antippen öffnen<select id="type"><option value="local">Dashboard</option><option value="web">Internetadresse</option></select></label><label id="local">Dashboard<select id="list"></select></label><label id="manual"><span></span><input id="url" autocomplete="off" spellcheck="false"></label><p role="alert"></p><p>Bahnhof, Richtungen und Live-Pause stellst du im OEPV-Planer unter Einstellungen ein.</p>';
    this.q = (s) => root.querySelector(s);
    this.mode = this.q("#type");
    this.list = this.q("#list");
    this.input = this.q("#url");
    this.mode.onchange = () => {
      this.input.value =
        this.mode.value === "web"
          ? this.web || ""
          : this.local || compactDefault;
      this.options();
      this.update();
    };
    this.list.onchange = () => {
      this.input.value = this.list.value || this.local || compactDefault;
      this.update();
      if (!this.list.value) this.input.focus();
    };
    this.input.oninput = () => this.update();
  }
  set hass(h) {
    if (this.panels === h.panels) return;
    this.panels = h.panels;
    if (this.config && this.list.value !== "") this.options();
  }
  setConfig(config) {
    const target = config.ziel || compactDefault;
    const prev = this.config;
    this.config = config;
    if (prev && prev.ziel === config.ziel) return;
    this.mode.value = target.startsWith("/") ? "local" : "web";
    if (this.mode.value === "web") this.web = target;
    else this.local = target;
    this.input.value = target;
    this.options();
    this.update(false);
  }
  options() {
    this.list.replaceChildren();
    const add = (name, value) => this.list.add(new Option(name, value));
    add("OEPV-Planer · Abfahrten", compactDefault);
    const dashboards = Object.values(this.panels || {}).filter(
      (x) => x.component_name === "lovelace" && x.url_path,
    );
    for (const x of dashboards.sort((a, b) =>
      (a.title || a.url_path).localeCompare(b.title || b.url_path, "de"),
    ))
      if (x.url_path !== "oepv-planer")
        add(x.title || x.url_path, "/" + x.url_path);
    add("Anderen Dashboard-Pfad eingeben", "");
    this.list.value = this.input.value;
    if (this.list.selectedIndex < 0) this.list.value = "";
  }
  update(emit = true) {
    const web = this.mode.value === "web",
      value = this.input.value.trim();
    this.q("#local").hidden = web;
    this.q("#manual").hidden = !web && !!this.list.value;
    this.q("span").textContent = web
      ? "Internetadresse (HTTPS)"
      : "Dashboard-Pfad";
    this.input.placeholder = web
      ? "https://example.org/"
      : "/oepv-planer/abfahrten";
    const alert = this.q("[role=alert]");
    try {
      compactTarget(value);
      if (web !== /^https:\/\//i.test(value)) throw Error();
    } catch {
      alert.textContent =
        (web
          ? "Gib eine vollständige HTTPS-Adresse ohne Zugangsdaten ein."
          : "Der interne Pfad muss mit / beginnen.") +
        " Bis dahin bleibt das bisherige Ziel erhalten.";
      this.input.setAttribute("aria-invalid", "true");
      return;
    }
    this.input.removeAttribute("aria-invalid");
    alert.textContent = "";
    if (web) this.web = value;
    else this.local = value;
    if (!emit || value === this.config.ziel) return;
    this.config = { ...this.config, ziel: value };
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        bubbles: true,
        composed: true,
        detail: { config: this.config },
      }),
    );
  }
}
if (!customElements.get("oepv-kompakt-editor"))
  customElements.define("oepv-kompakt-editor", OepvCompactEditor);
window.customCards ??= [];
if (!window.customCards.some((card) => card.type === "oepv-kompakt"))
  window.customCards.push({
    type: "oepv-kompakt",
    name: "OEPV-Planer – Kompaktkarte",
    description:
      "Je fünf Abfahrten in beide Richtungen mit wählbarem Klickziel.",
    preview: true,
  });
if (!customElements.get("oepv-abfahrten"))
  customElements.define("oepv-abfahrten", OepvBoard);
if (!customElements.get("oepv-kompakt"))
  customElements.define("oepv-kompakt", OepvCompact);
