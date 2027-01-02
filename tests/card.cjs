// SPDX-License-Identifier: EUPL-1.2
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const { window: w } = new JSDOM("<body></body>", {
  url: "https://example.test",
  runScripts: "outside-only",
  pretendToBeVisual: true,
});
let t = 1792888200;
w.Date.now = () => t * 1000;
w.IntersectionObserver = class {
  constructor(cb) {
    this.cb = cb;
  }
  observe() {
    this.cb([{ isIntersecting: true }]);
  }
  disconnect() {}
};
w.structuredClone = structuredClone;
const baseline = !!process.argv[2];
w.eval(
  fs.readFileSync(
    process.argv[2] ||
      path.join(
        __dirname,
        "../custom_components/oepv_planer/www/oepv-planer-card.js",
      ),
    "utf8",
  ) +
    (baseline
      ? ""
      : "\nwindow.checkUI={departureRow,mapView,approach,usagePanel};"),
);
if (!baseline) {
  const { departureRow, mapView, approach, usagePanel } = w.checkUI;
  const usage = usagePanel(
    {
      since: "<svg>",
      periods: [{ label: "Heute", start: "2026-01-01", end: "2026-01-01" }],
    },
    0,
  );
  assert.match(usage, /&lt;svg&gt;/);
  assert.doesNotMatch(usage, /<svg>/);
  const x = {
    planned: t + 600,
    actual: t + 600,
    kind: "PROPAGATED",
    line: "R",
    dest: "Z",
  };
  const row = (changes = {}, compact = false, stale = false) =>
    departureRow({ ...x, ...changes }, compact, stale);
  assert.match(row(), /class="ontime">\+0 · geschätzt/);
  assert.match(row(), /Gleis offen.*in 10 min/);
  assert.match(row({ track: "3", old: "1" }), /Gl. 3.*statt 1 · in 10 min/);
  assert.match(row({ kind: "PREDICTED" }, true), /\+0 · Prognose/);
  assert.match(row({ kind: "OBSERVED" }), /\+0 · bestätigt/);
  assert.match(row({ kind: "NO_RT_DATA" }), /laut Fahrplan/);
  for (const change of [
    { hasPlan: false },
    { actual: t + 605 },
    { cancelled: true },
    { kind: "INCONSISTENT_RT" },
    { kind: "NO_RT_DATA" },
  ])
    assert.doesNotMatch(row(change), /ontime|\+0/);
  assert.doesNotMatch(row({}, false, true), /ontime|\+0/);
  const map = (n, b) =>
    mapView({ legs: [{ a: { lon: n, lat: n }, via: [], b }] }, true, false);
  const target = { lon: 10, lat: 50 };
  assert.equal(map(2, target), map(30, target));
  assert.match(map(2, target), /marker=50,10/);
  for (const invalid of [{}, { lon: 10, lat: 91 }, null])
    assert.doesNotMatch(map(2, invalid), /iframe/);
  const leg = {
    a: { name: "B" },
    before: [{ name: "A" }],
    start: t + 100,
    position: { index: 0, fraction: 0, received: t },
  };
  assert.match(approach({ legs: [leg] }, false), /Messzeit unbekannt/);
  leg.position.received -= 90;
  assert.match(approach({ legs: [leg] }, false), /Abruf veraltet/);
  console.log("Abfahrtsstatus, Zielbereich und Zeitversatz OK");
}
const el = w.document.createElement("oepv-planer-card"),
  root = el.shadowRoot;
const point = { label: "<svg onload=bad()>", ref: "X", tag: "Ort" };
const cfg = {
  revision: 0,
  stations: {},
  iris: false,
  favorites: [point],
  routes: [1, 2, 3, 4].map((n) => ({
    id: String(n),
    name: "Test " + n,
    a: point,
    b: point,
    local: true,
  })),
};
const stop = {
  name: "Ort",
  id: "Y",
  lat: 52,
  lon: 12,
  arrKind: "PREDICTED",
  arr: t + 120,
};
function ride(start) {
  return {
    a: stop,
    b: stop,
    ride: true,
    start,
    planStart: start,
    end: start + 300,
    planEnd: start + 300,
    via: [],
    line: "S1",
    destination: "Y",
  };
}
const j = {
  start: t + 480,
  end: t + 1265,
  legs: [ride(t + 480), ride(t + 965)],
  changes: [
    {
      at: stop,
      time: t + 780,
      planned: 185,
      gap: 185,
      walk: 180,
      buffer: 5,
      tight: true,
    },
  ],
};
const d = {
  options: [j, structuredClone(j)],
  stamp: t,
  stamps: { plan: t, trip: t - 30, iris_plan: t - 1800 },
  notes: [],
};
const pending = [],
  calls = [];
el.hass = {
  user: { is_admin: true },
  callWS: async (msg) => {
    calls.push(msg);
    if (msg.op === "load") return cfg;
    if (msg.alternative)
      return new Promise((ok, fail) => pending.push({ ok, fail }));
    if (msg.op === "search") return [point];
    if (msg.op === "log") return [];
    return { ...structuredClone(d), serverTime: t };
  },
};
const step = () => new Promise((r) => setImmediate(r));
const button = (k) => root.querySelector('[data-act="' + k + '"]');
const act = async (k) => {
  assert(button(k), k);
  button(k).click();
  await step();
};
const key = async (n, k) => {
  n.dispatchEvent(new w.KeyboardEvent("keydown", { key: k, bubbles: true }));
  await step();
};
(async () => {
  // A fast tablet must not turn a fresh journey into stale data.
  w.Date.now = () => (t + 360) * 1000;
  w.document.body.append(el);
  await step();
  assert.equal(calls.length, 5);
  assert(calls.filter((x) => x.op === "route").every((x) => !("when" in x)));
  const row = root.querySelector("article");
  let replaced = 0;
  const start = performance.now();
  for (let n = 0; n < 12; n++) {
    const before = root.querySelector("article");
    el.draw(true);
    if (before !== root.querySelector("article")) replaced++;
  }
  console.log(
    "12 ticks",
    Math.round(performance.now() - start),
    "ms, row replacements",
    replaced,
  );
  if (baseline) return;
  assert.equal(row, root.querySelector("article"));
  assert.match(root.querySelector(".countdown").textContent, /8 min/);
  assert.doesNotMatch(root.textContent, /Stand veraltet/);
  assert.match(row.textContent, /5.s Puffer/);
  assert(!root.querySelector("svg"));
  assert(!root.querySelector("iframe"));
  await act("compare");
  assert.match(root.textContent, /IRIS-Sollplan/);
  const first = button("alt:0:0");
  first.focus();
  t += 60;
  el.draw(true);
  assert.equal(root.activeElement, first);
  assert.match(root.querySelector(".countdown").textContent, /7 min/);
  assert.equal(calls.length, 5);
  assert(calls.filter((x) => x.op === "route").every((x) => !("when" in x)));
  await act("alt:0:0");
  await act("alt:1:0");
  assert.equal(calls.at(-1).when, j.changes[0].time);
  pending[1].ok({ error: "neu" });
  await step();
  pending[0].ok({ error: "alt" });
  await step();
  assert.equal(el.states["1"].alt.error, "neu");
  await act("alt:0:0");
  pending[2].fail(new Error("offline"));
  await step();
  assert.match(root.textContent, /Alternative konnte nicht/);
  await act("osm");
  const frame = root.querySelector("iframe");
  assert.equal(frame.getAttribute("referrerpolicy"), "no-referrer");
  assert(frame.hasAttribute("sandbox"));
  t += 210;
  el.draw(true);
  assert.equal(root.querySelector("iframe"), frame);
  assert(!button("alt:0:0"));
  assert.match(root.textContent, /Stand veraltet/);
  await act("schema");
  await act("edit");
  const query = root.querySelector("#query");
  query.value = "Ort";
  await key(query, "Enter");
  assert.equal(calls.at(-1).op, "search");
  await key(root.querySelector("#query"), "Escape");
  assert(!root.querySelector(".sheet"));
  await act("settings");
  await act("log");
  let downloaded = false;
  w.URL.createObjectURL = () => "blob:local";
  w.URL.revokeObjectURL = () => {};
  w.HTMLAnchorElement.prototype.click = function () {
    downloaded = this.download;
  };
  await act("export");
  assert.equal(downloaded, "oepv-planer-diagnose.json");
  await act("close");
  el.h.user.is_admin = false;
  await act("settings");
  assert(!button("log") && !button("stations"));
  await act("close");
  const l = el.states["1"].data.options[0].legs[0];
  l.before = [{ name: "A", depKind: "OBSERVED", dep: t, depPlan: t }];
  l.a.arr = t;
  el.states["1"].data.stamp = t;
  el.states["1"].data.stamps.trip = t;
  w.Array.prototype.findLastIndex = undefined;
  el.draw();
  assert(!root.querySelector(".rail strong"));
  assert(!root.innerHTML.includes("NaN"));
  l.a.arr = t + 100;
  el.draw();
  assert(root.querySelector(".rail strong"));
  t += 101;
  el.draw(true);
  assert(!root.querySelector(".rail strong"));
  l.before[0].dep = t + 10;
  l.a.arr = t + 100;
  const count = calls.length;
  el.draw();
  assert(!root.querySelector(".rail strong"));
  t += 15;
  el.draw(true);
  assert(
    root.querySelector(".rail strong"),
    "Marker muss beim Zeittakt starten",
  );
  const rail = root.querySelector(".rail");
  el.draw(true);
  assert.equal(rail, root.querySelector(".rail"));
  l.before[0].depKind = "PREDICTED";
  el.draw(true);
  assert(!root.querySelector(".rail strong"));
  assert.equal(calls.length, count);
  // Check visible labels, route selection and the 15-second display tick.
  const journeys = el.states["1"].data.options;
  const firstLeg = journeys[0].legs[0];
  firstLeg.before = [
    { name: "Testhalt A", depKind: "OBSERVED", dep: t - 30, depPlan: t - 30 },
    { name: "Testhalt B", arrKind: "PREDICTED", arr: t + 45 },
  ];
  firstLeg.a = { ...firstLeg.a, name: "Beispielstadt" };
  journeys[1].legs[0].before = [{ name: "<svg>Test", depKind: "PREDICTED" }];
  el.states["1"].data.stamp = t;
  el.states["1"].data.stamps.trip = t;
  await act("trip:0");
  assert.deepEqual(
    [...root.querySelectorAll(".schema .rail li span")].map(
      (x) => x.textContent,
    ),
    ["Testhalt A", "Testhalt B", "Beispielstadt"],
  );
  assert.match(root.querySelector(".side .rail").textContent, /Testhalt A/);
  assert.equal(
    root.querySelector(".schema .legend").textContent,
    "BestätigtGeschätztFahrplan",
  );
  firstLeg.start = t + 200;
  firstLeg.position = { index: 0, fraction: 0.4, received: t };
  el.draw(true);
  assert.match(
    root.querySelector(".schema .railStatus").textContent,
    /bahn\.jetzt.*Messzeit unbekannt/,
  );
  assert.equal(root.querySelector(".schema strong.reported").style.top, "40%");
  firstLeg.position.received -= 91;
  el.draw(true);
  assert(!root.querySelector(".schema strong.reported"));
  delete firstLeg.position;
  firstLeg.before[0].depKind = "NO_RT_DATA";
  firstLeg.before[1].arrPlan = t + 45;
  el.draw(true);
  assert(root.querySelector(".schema strong.schedule"));
  firstLeg.before[0].depKind = "OBSERVED";
  el.draw(true);
  assert.match(
    root.querySelector(".schema .boarding").textContent,
    /BeispielstadtEinstieg/,
  );
  assert(!root.querySelector(".ridePath").textContent.includes("Testhalt A"));
  assert(root.querySelector(".schema .rail strong"));
  t += 46;
  el.draw(true);
  assert(!root.querySelector(".schema .rail strong"));
  assert.match(
    root.querySelector(".schema .railStatus").textContent,
    /Abfahrt bestätigt/,
  );
  await act("trip:1");
  assert(!root.querySelector(".schema svg"));
  assert.match(root.querySelector(".schema .rail").textContent, /<svg>Test/);
  assert(!root.querySelector(".schema .rail strong"));
  assert.match(
    root.querySelector(".schema .railStatus").textContent,
    /Zulauf laut Fahrplan/,
  );
  await act("trip:0");
  firstLeg.before[1].arr = t + 500;
  el.draw();
  assert(root.querySelector(".schema .rail strong"));
  t += 301;
  el.draw(true);
  assert(!root.querySelector(".schema .rail strong"));
  assert.equal(calls.length, count);
  console.log("Zulauf und Schema OK");
  w.structuredClone = undefined;
  delete el.cfg.iris;
  delete el.cfg.stations;
  await act("edit");
  assert(root.querySelector("#query"), "Dialog ohne structuredClone");
  root.querySelector("#name").value = "Andere Strecke";
  await act("close");
  assert.equal(el.cfg.routes[0].name, "Test 1");
  assert(!root.querySelector(".sheet"));
  await act("settings");
  assert(!button("log") && !button("stations"));
  await act("close");
  console.log("Kartenregressionen OK");
  for (const tag of ["oepv-abfahrten", "oepv-kompakt"]) {
    const board = w.document.createElement(tag),
      ops = [];
    assert.throws(() => board.setConfig({ ziel: "javascript:alert(1)" }));
    board.setConfig({ ziel: "/oepv-planer/abfahrten" });
    const group = Array.from({ length: 5 }, (_, i) => ({
      line: "S 2",
      planned: t + 600 + i * 60,
      actual: t + 600 + i * 60,
      dest: "<svg>",
    }));
    w.Date.now = () => (t + (tag === "oepv-kompakt" ? -180 : 180)) * 1000;
    board.hass = {
      user: { is_admin: true },
      callWS: async ({ op }) => {
        ops.push(op);
        return {
          stations: ["Beispielstadt", "Musterort Nord", "Musterort Süd"].map(
            (label) => ({
              label,
            }),
          ),
          stamp: t,
          serverTime: t,
          groups: [group, group],
        };
      },
    };
    w.document.body.append(board);
    await new Promise((resolve) => setImmediate(resolve));
    assert.deepEqual(ops, ["departures"]);
    assert.doesNotMatch(board.shadowRoot.textContent, /veraltet/);
    t += 121;
    board.draw();
    assert.match(board.shadowRoot.textContent, /veraltet/);
    t -= 121;
    board.draw();
    assert.equal(board.shadowRoot.querySelectorAll(".row").length, 10);
    assert(!board.shadowRoot.querySelector("svg"));
    for (const source of [
      "https://transitous.org/sources/",
      "https://www.openstreetmap.org/copyright",
    ]) {
      assert(board.shadowRoot.querySelector('footer a[href="' + source + '"]'));
    }
    if (tag === "oepv-kompakt")
      assert.equal(
        board.shadowRoot.querySelector("a").getAttribute("href"),
        "/oepv-planer/abfahrten",
      );
    board.hass = {
      user: { is_admin: true },
      callWS: async () => ({ stations: [], groups: [[], []], stamp: 0 }),
    };
    await board.refresh();
    assert.match(board.shadowRoot.textContent, /Abfahrtsmonitor einrichten/);
    assert.equal(board.shadowRoot.querySelectorAll(".row").length, 0);
    board.h.callWS = async () => ({
      stations: [],
      groups: [[], []],
      paused: true,
      stamp: 0,
    });
    await board.refresh();
    assert.match(board.shadowRoot.textContent, /Live-Abrufe pausiert/);
    if (tag === "oepv-abfahrten") {
      board.h.user.is_admin = false;
      board.data.canManage = true;
      board.draw();
      assert(board.shadowRoot.querySelector('[data-act="settings"]'));
      board.data.canManage = false;
      board.draw();
      assert(!board.shadowRoot.querySelector('[data-act="settings"]'));
      board.h.user.is_admin = true;
      let saves = 0;
      board.h.callWS = async ({ op }) => {
        if (op === "load") return { monitor: [], revision: 1 };
        if (op === "save") saves++;
        return { stations: [], groups: [[], []], stamp: 0 };
      };
      await board.action("settings");
      assert.equal(
        board.shadowRoot.querySelectorAll('[data-act^="edit:"]').length,
        3,
      );
      await board.action("save");
      assert.equal(saves, 0);
      assert.match(board.shadowRoot.textContent, /drei verschiedene/);
      await board.action("edit:0");
      const term = board.shadowRoot.querySelector("#term");
      let finish;
      board.h.callWS = () =>
        new Promise((ok) => {
          finish = ok;
        });
      term.value = "Test";
      await key(term, "Enter");
      assert.equal(typeof finish, "function");
      await board.action("edit:1");
      finish([{ tag: "Haltestelle", label: "Alt" }]);
      await step();
      assert.equal(board.panel.options, null);
      await board.action("close");
    }
    board.remove();
  }
  console.log("Monitor und Kompaktkarte OK");
  assert.equal(
    w.customElements.get("oepv-kompakt").getStubConfig().ziel,
    "/oepv-planer/abfahrten",
  );
  const compact = w.customElements.get("oepv-kompakt");
  assert.equal(
    w.customCards.filter((x) => x.type === "oepv-kompakt" && x.preview).length,
    1,
  );
  const editor = compact.getConfigElement(),
    changes = [];
  editor.addEventListener("config-changed", (e) =>
    changes.push(e.detail.config),
  );
  editor.setConfig({
    type: "custom:oepv-kompakt",
    ...compact.getStubConfig(),
    extra: true,
  });
  editor.hass = {
    panels: {
      home: {
        component_name: "lovelace",
        url_path: "dashboard-home",
        title: "Mein Zuhause",
      },
    },
  };
  editor.list.value = "/dashboard-home";
  editor.list.onchange();
  assert.equal(changes.at(-1).ziel, "/dashboard-home");
  editor.mode.value = "web";
  editor.mode.onchange();
  for (const url of [
    "javascript:alert(1)",
    "https://name:pw@example.org",
    "//example.org",
    "http://example.org",
  ]) {
    editor.input.value = url;
    editor.input.oninput();
    assert.equal(changes.length, 1);
  }
  editor.input.value = "https://example.org/";
  editor.input.oninput();
  assert.equal(changes.at(-1).ziel, "https://example.org/");
  assert(changes.at(-1).extra);
  editor.mode.value = "local";
  editor.mode.onchange();
  assert.equal(changes.at(-1).ziel, "/dashboard-home");
  const picker = w.document.createElement("hui-card-picker"),
    preview = new compact();
  preview.setConfig(compact.getStubConfig());
  let queries = 0;
  preview.hass = {
    callWS: () => {
      queries++;
    },
  };
  picker.attachShadow({ mode: "open" }).append(preview);
  w.document.body.append(picker);
  assert.equal(queries, 0);
  assert(preview.shadowRoot.textContent.includes("Beispieldaten"));
  assert.equal(preview.shadowRoot.querySelectorAll(".row").length, 10);
  picker.remove();
  console.log("Auswahlmenü, Vorschau und Editor OK");
  const settings = w.document.createElement("oepv-planer-card"),
    events = [];
  settings.setConfig({ einstellungen: true });
  let state = {
    ...cfg,
    revision: 0,
    paused: false,
    stations: {},
    monitor: ["A", "B", "C"].map((label) => ({ label, ref: label })),
  };
  settings.hass = {
    user: { is_admin: true },
    callWS: async ({ op, prefs }) => {
      events.push(op);
      if (op === "save") state = { ...prefs, revision: state.revision + 1 };
      return state;
    },
  };
  w.document.body.append(settings);
  await new Promise((resolve) => setImmediate(resolve));
  const trigger = async (act) =>
    settings.action(
      settings.shadowRoot.querySelector('[data-act="' + act + '"]'),
    );
  await trigger("pause");
  assert(state.paused);
  await trigger("pause");
  assert(!state.paused);
  await trigger("monitor");
  assert(settings.shadowRoot.textContent.includes("Bahnhöfe"));
  await trigger("close");
  assert.deepEqual(events, ["load", "save", "save", "load"]);
  await trigger("positions");
  assert(state.positions);
  assert(
    settings.shadowRoot.querySelector('footer a[href="https://bahn.jetzt/"]'),
  );
  await trigger("positions");
  assert(!state.positions);
  assert(
    !settings.shadowRoot.querySelector('footer a[href="https://bahn.jetzt/"]'),
  );
  await trigger("stations");
  await trigger("savestations");
  assert.equal(settings.dialog, null);
  const incidents = Array.from({ length: 5000 }, (_, i) => ({
    key: i < 51 ? "1/IRIS/Fahrt" : "Monitor/Transitous/Abfahrten",
    start: t - 150000,
    last: t - i,
    count: 2,
    end: i === 50 ? t : null,
    error: "<svg>Fehler",
    ...(i < 51 ? { httpStatus: 503, durationMs: 120 } : {}),
  }));
  const panel = settings.shadowRoot;
  let loads = 0;
  settings.h.callWS = async ({ op }) => {
    assert.equal(op, "log");
    loads++;
    return incidents;
  };
  const filter = (field, value) => {
    const sel = panel.querySelector('[data-log-filter="' + field + '"]');
    sel.value = value;
    sel.dispatchEvent(new w.Event("change", { bubbles: true }));
  };
  await trigger("log");
  assert.equal(panel.querySelectorAll(".incident").length, 50);
  assert.match(panel.textContent, /1–50 von 5000/);
  assert.match(panel.textContent, /HTTP 503 · Letzter Abruf: 120 ms/);
  assert(!panel.querySelector(".incident svg"));
  filter("source", "IRIS");
  await trigger("lognext");
  assert.equal(panel.querySelectorAll(".incident").length, 1);
  assert.match(panel.textContent, /51–51 von 51/);
  let exported;
  w.URL.createObjectURL = (blob) => {
    exported = blob;
    return "blob:test";
  };
  w.URL.revokeObjectURL = () => {};
  w.HTMLAnchorElement.prototype.click = () => {};
  await trigger("export");
  const file = await new Promise((resolve) => {
    const reader = new w.FileReader();
    reader.onload = () => resolve(JSON.parse(reader.result));
    reader.readAsText(exported);
  });
  assert.equal(file.length, 51);
  assert(file.every((x) => x.key.includes("/IRIS/")));
  filter("status", "closed");
  assert.equal(panel.querySelectorAll(".incident").length, 1);
  assert.match(panel.textContent, /Behoben/);
  filter("source", "Transitous");
  assert.match(panel.textContent, /Keine passenden Vorfälle/);
  filter("status", "open");
  assert.match(panel.textContent, /1–50 von 4949/);
  assert.doesNotMatch(panel.textContent, /HTTP |Letzter Abruf/);
  assert.equal(loads, 1);
  await trigger("close");
  console.log("Diagnose mit 5.000 Vorfällen, Filter und Export OK");
  // Start with no real stations and fill the last direction first.
  settings.cfg.monitor = [];
  settings.h.callWS = async ({ op, text, prefs }) => {
    if (op === "search")
      return [{ label: text, ref: text, tag: "Haltestelle" }];
    assert.equal(op, "save");
    state = { ...prefs, revision: state.revision + 1 };
    return state;
  };
  await trigger("monitor");
  assert.equal(
    settings.shadowRoot.querySelectorAll('[data-act^="edit:"]').length,
    3,
  );
  assert.match(settings.shadowRoot.textContent, /nur Schienenverkehr/);
  await trigger("edit:0");
  const field = settings.shadowRoot.querySelector("#term");
  field.value = "Start";
  await key(field, "Enter");
  assert.equal(settings.dialog.options[0].ref, "Start");
  const normalCall = settings.h.callWS;
  const searches = [];
  settings.h.callWS = () => new Promise((resolve) => searches.push(resolve));
  const runSearch = (term) => {
    settings.shadowRoot.querySelector("#term").value = term;
    return trigger("find");
  };
  const old = runSearch("Alt");
  await trigger("edit:1");
  searches.shift()([{ tag: "Haltestelle", label: "Alt" }]);
  await old;
  assert.equal(settings.dialog.options, null);
  const a = runSearch("Alt"),
    b = runSearch("Neu");
  searches.pop()([{ tag: "Haltestelle", label: "Neu" }]);
  await b;
  searches.pop()([{ tag: "Haltestelle", label: "Alt" }]);
  await a;
  assert.equal(settings.dialog.options[0].label, "Neu");
  settings.h.callWS = normalCall;
  const pick = async (index, name) => {
    await trigger("edit:" + index);
    settings.shadowRoot.querySelector("#term").value = name;
    await trigger("find");
    await trigger("pick:0");
  };
  await pick(2, "Nord");
  await trigger("save");
  assert(settings.dialog);
  await pick(0, "Start");
  await pick(1, "Nord");
  await trigger("save");
  assert(settings.dialog);
  await pick(1, "West");
  await trigger("save");
  assert.equal(settings.dialog, null);
  assert.equal(state.monitor.map((s) => s.ref).join(","), "Start,West,Nord");
  const people = [
    { name: "<svg>Admin", id: "a", role: "owner", fixed: true, active: true },
    {
      name: "Alt",
      id: "c",
      active: false,
      fixed: true,
      revocable: true,
      role: "none",
    },
    { name: "Test", id: "b", role: "none", active: true },
  ];
  const actions = [];
  settings.h.callWS = async (msg) => {
    actions.push(msg);
    return { people, revision: 0 };
  };
  await trigger("accounts");
  assert.equal(
    settings.shadowRoot.querySelectorAll("select[data-account]").length,
    1,
  );
  assert(!settings.shadowRoot.querySelector("svg"));
  settings.shadowRoot.querySelector("select[data-account]").value = "view";
  settings.shadowRoot.querySelector("[data-revoke]").checked = true;
  await trigger("applyroles");
  assert.equal(actions[1].op, "set_roles");
  assert.equal(JSON.stringify(actions[1].changes), '{"b":"view","c":"none"}');
  await trigger("close");
  settings.cfg = { ...state, readOnly: true };
  settings.draw();
  assert(!settings.shadowRoot.querySelector('[data-act="accounts"]'));
  settings.config = {};
  settings.draw();
  assert(!settings.shadowRoot.querySelector('[data-act="edit"]'));
  settings.remove();
  console.log("Zentrale Einstellungen und Pause OK");
  const warnings = [];
  const original = w.customElements.get("oepv-planer-card");
  w.console.warn = (message) => warnings.push(message);
  w.eval(
    fs.readFileSync(
      path.join(
        __dirname,
        "../custom_components/oepv_planer/www/oepv-planer-card.js",
      ),
      "utf8",
    ),
  );
  assert.equal(warnings.length, 1);
  assert.match(warnings[0], /mehrfach geladen/);
  assert.equal(w.customElements.get("oepv-planer-card"), original);
  assert.equal(
    w.customCards.filter((x) => x.type === "oepv-kompakt").length,
    1,
  );
  console.log("Doppelte Kartenressource OK");
})()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(() => w.close());
