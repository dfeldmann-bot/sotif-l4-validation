/* The three things to try on the chain page: budgets, one crossing encounter, unlisted conditions. Start values come from the evidence. */
(function () {
  "use strict";
  const $ = (s, r) => (r || document).querySelector(s), $$ = (s, r) => [...(r || document).querySelectorAll(s)];
  const data = JSON.parse($("#data").textContent), SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹";
  const num = (v, d = 3) => {
    if (!isFinite(v)) return "–";
    if (v === 0) return "0";
    const p = Math.floor(Math.log10(Math.abs(Number(v.toPrecision(d)))));
    if (p >= 7 || p <= -4) return (v / 10 ** p).toFixed(d - 1).replace(/\.?0+$/, "") + "·10" + (p < 0 ? "⁻" : "") + [...String(Math.abs(p))].map(c => SUP[c]).join("");
    const e = Math.max(d - 1 - p, 0), r = Number(v.toPrecision(d));
    return r.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: e });
  };
  const NS = "http://www.w3.org/2000/svg";
  function el(parent, tag, attrs, text) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) String(text).split(/(?<=10)([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)/).forEach((t, i) => { if (!i) e.textContent = t; else if (t) { const s = document.createElementNS(NS, "tspan"); s.setAttribute("dy", i % 2 ? "-5" : "5"); s.setAttribute("font-size", i % 2 ? "10" : "13"); s.textContent = i % 2 ? [...t].map(c => c === "⁻" ? "−" : SUP.indexOf(c)).join("") : t; e.append(s); } }); parent.append(e); return e; }
  function sheet(box, h, label) { box.textContent = ""; const w = Math.max(280, box.clientWidth), s = el(box, "svg", { class: "plot", viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": label }); return [s, w]; }
  function redraw(box, f) { new ResizeObserver(() => { if (box.dataset.w !== String(box.clientWidth)) { box.dataset.w = box.clientWidth; f(); } }).observe(box); }

  /* ---- budgets ---- */
  if (data.budget && $("#b-rows")) {
    const box = $("#b-rows"), out = $("#b-out"), B = data.budget, top = B.share * B.factor;
    let group = "pedestrian", e;
    const at = x => Math.min(100 * x / top, 100) + "%";
    function build() {
      const g = B.groups[group];
      e = e || g.ls.map(l => l.e);
      box.textContent = "";
      g.ls.forEach((l, i) => {
        const row = document.createElement("div");
        row.className = "b-row";
        row.innerHTML = `<label><span><b></b> <span></span></span><input type="range" min="0" max="${Math.max(...g.ls.map(x => x.e)) * 2}" step="0.1"><span class="sm"></span></label><div class="b-bar"><i class="fill"></i><i class="limit"></i>${l.bound == null ? "" : '<i class="m bound"></i>'}</div>`;
        $("b", row).textContent = l.id; $("b + span", row).textContent = l.name;
        const s = $("input", row);
        s.value = e[i];
        s.addEventListener("input", () => { e[i] = +s.value; show(); });
        box.append(row);
      });
      const axis = document.createElement("div");
      axis.className = "b-row b-ax";
      axis.innerHTML = `<div class="sm"></div><div class="b-bar">${[0, 1, 2].map(t => `<span style="left:${at(t)}">${t} A</span>`).join("")}</div>`;
      box.append(axis);
      show();
    }
    function show() {
      const g = B.groups[group], b = RX1.budgets(g.A, B.share, e), over = [];
      $$(".b-row:not(.b-ax)", box).forEach((row, i) => {
        const l = g.ls[i];
        $(".sm", row).textContent = `${num(e[i])} per hour, budget ${num(b[i] / g.A, 2)} A`;
        $(".fill", row).style.width = at(b[i] / g.A); $(".limit", row).style.left = at(B.factor * b[i] / g.A);
        if (l.bound != null) { $(".bound", row).style.left = at(l.bound / g.A); if (l.bound > B.factor * b[i]) over.push(l.id); }
      });
      out.textContent = `Bar: budget b. Dashed line: limit ${B.factor} b.` + (B.release ? ` Bracket: upper bound of ${B.release}. ` + (over.length ? `${over.join(" and ")} ${over.length > 1 ? "are" : "is"} above the limit with these numbers.` : "All scenarios are below their limits.") : "") + " In the programme these numbers are frozen before the drive.";
    }
    $$("#b-groups button").forEach(x => x.addEventListener("click", () => { $$("#b-groups button").forEach(y => y.setAttribute("aria-pressed", y === x)); group = x.dataset.group; e = null; build(); }));
    $("#b-reset").addEventListener("click", () => { e = null; build(); });
    build();
  }

  /* ---- one crossing encounter ---- */
  if (data.crossing) {
    const C = data.crossing, now = { ...C.start }, time = $("#x-time"), speed = $("#x-speed"), out = $("#x-out"), keys = Object.keys(C.range);
    const run = kmh => RX1.crossing({ ...C.fixed, v0: kmh / 3.6, s0: now.s0, t_arr: now.t_arr, y_open: now.y_open, D: now.D });
    const kmh = v => num(3.6 * v, 2) + " km/h";
    function words(r) {
      if (r.coll) return `contact at ${kmh(r.vz)}, risk of serious harm ${num(100 * RX1.injury(r.v_imp, C.fixed.age, C.curve)[0], 2)} % at age ${C.fixed.age}`;
      if (r.g1 > 0) return `stops ${num(r.g1, 2)} m before the path of the person`;
      return r.tz < now.t_arr ? `passes ${num(now.t_arr - r.tz, 2)} s before the person comes` : `arrives ${num(r.tz - r.t_out, 2)} s after the person has left`;
    }
    function track(r, v, end) {                              /* distance to the crossing over time */
      const a = C.fixed.a, pts = [[0, now.s0]], stop = v / a, brakes = r.t_b < now.s0 / v;
      if (!brakes) { pts.push([r.tz, 0], [r.tz + 4 / v, -4]); return pts; }
      pts.push([r.t_b, now.s0 - v * r.t_b]);
      const last = r.g1 > 0 ? stop : (v - r.vz) / a;
      for (let i = 1; i <= 24; i++) { const t = last * i / 24; pts.push([r.t_b + t, now.s0 - v * r.t_b - v * t + a * t * t / 2]); }
      if (r.g1 > 0) pts.push([end, r.g1]); else pts.push([r.tz + 4 / Math.max(r.vz, 0.5), -4]);
      return pts;
    }
    function draw() {
      const free = run(now.v0), vc = Math.min(now.v0, now.cap), cap = run(vc), h = 270, [s, w] = sheet(time, h, "Distance to the crossing over time, with and without the cap");
      const end = Math.min(Math.max(free.t_out, free.tz, cap.tz, now.t_arr) + 1, 24), L = 42, R = 10, T = 24, B = 38, lo = -5;
      const X = t => L + t / end * (w - L - R), Y = d => T + (now.s0 - d) / (now.s0 - lo) * (h - T - B);
      const line = (cls, pts) => el(s, "path", { class: cls, d: "M" + pts.filter(p => p[0] <= end + 0.01).map(p => X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1)).join("L") });
      el(s, "text", { class: "an", x: 2, y: 12 }, "distance to the crossing, m"); el(s, "text", { class: "an", x: w - R, y: h - 4, "text-anchor": "end" }, "time, s");
      for (let d = 0; d <= now.s0; d += now.s0 > 40 ? 20 : 10) { el(s, "line", { class: "grid", x1: L, x2: w - R, y1: Y(d), y2: Y(d) }); el(s, "text", { x: L - 6, y: Y(d) + 4, "text-anchor": "end" }, d); }
      for (let t = 0; t <= end; t += end > 12 ? 4 : 2) el(s, "text", { x: X(t), y: h - B + 18, "text-anchor": "middle" }, t);
      el(s, "line", { class: "base", x1: L, x2: w - R, y1: Y(0), y2: Y(0) });
      if (free.t_vis < now.t_arr) line("sees", [[free.t_vis, 0], [now.t_arr, 0]]);
      line("person", [[now.t_arr, 0], [Math.min(free.t_out, end), 0]]);
      line("free", track(free, now.v0 / 3.6, end)); line("cap", track(cap, vc / 3.6, end));
      [free, cap].forEach(r => { if (r.coll) { const x = X(r.tz), y = Y(0); el(s, "path", { class: "hit", d: `M${x - 8},${y - 8}L${x + 8},${y + 8}M${x + 8},${y - 8}L${x - 8},${y + 8}` }); } });
      out.textContent = "";
      [["With the cap: ", cap], ["Without: ", free]].forEach(([a, r]) => { const b = document.createElement("b"); b.textContent = a; const t = document.createElement("span"); t.textContent = words(r) + ". "; out.append(b, t); });
      bands(vc);
      keys.forEach(k => { const x = $("#x-" + k); x.value = now[k]; $("#o-" + k).textContent = num(now[k]) + " " + x.dataset.unit; });
    }
    function bands(vc) {                                     /* the same encounter at every speed */
      const h = 170, [s, w] = sheet(speed, h, "Speed of RX-1 at the contact, for every approach speed"), [a, b] = C.range.v0, L = 42, R = 10, T = 24, B = 38;
      const X = v => L + (v - a) / (b - a) * (w - L - R), Y = v => h - B - v / 50 * (h - T - B), all = [];
      for (let v = a; v <= b + 1e-9; v += 0.25) { const r = run(v); all.push([v, r.coll ? 3.6 * r.vz : null, r.coll ? "contact" : r.g1 > 0 ? "stops" : r.tz < now.t_arr ? "passes first" : "comes later"]); }
      el(s, "text", { class: "an", x: 2, y: 12 }, "speed at the contact, km/h"); el(s, "text", { class: "an", x: w - R, y: h - 4, "text-anchor": "end" }, "approach speed, km/h");
      [0, 25, 50].forEach(v => { el(s, "line", { class: v ? "grid" : "base", x1: L, x2: w - R, y1: Y(v), y2: Y(v) }); el(s, "text", { x: L - 6, y: Y(v) + 4, "text-anchor": "end" }, v); });
      for (let v = 10; v <= b; v += 10) el(s, "text", { x: X(v), y: h - B + 18, "text-anchor": "middle" }, v);
      let i = 0;
      while (i < all.length) {
        let j = i;
        while (j + 1 < all.length && all[j + 1][2] === all[i][2]) j++;
        const x0 = X(all[i][0]), x1 = X(all[j][0] + (j + 1 < all.length ? 0.25 : 0));
        if (all[i][2] === "contact") {
          const top = all.slice(i, j + 1).map(p => X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1)).join("L");
          el(s, "path", { class: "band", d: `M${x0},${Y(0)}L${top}L${x1},${Y(0)}Z` }); el(s, "path", { class: "edge", d: "M" + top });
        }
        if (x1 - x0 > 7 * all[i][2].length) el(s, "text", { class: "name", x: (x0 + x1) / 2, y: Y(0) - (all[i][2] === "contact" ? 6 : 8), "text-anchor": "middle" }, all[i][2]);
        i = j + 1;
      }
      [["was", now.v0, "without"], ["now", vc, "cap"]].forEach(([c, v, n]) => { el(s, "line", { class: c, x1: X(v), x2: X(v), y1: T, y2: Y(0) }); el(s, "text", { class: "name", x: X(v) + 4, y: T + 9 }, n); });
    }
    keys.forEach(k => { const x = $("#x-" + k), [a, b, d] = C.range[k]; x.min = a; x.max = b; x.step = d; x.addEventListener("input", () => { now[k] = +x.value; draw(); }); });
    ["good", "bad"].forEach(k => $("#x-" + k).addEventListener("click", () => { Object.assign(now, C.start, C[k]); draw(); }));
    redraw(time, draw); draw();
  }

  /* ---- unlisted conditions ---- */
  if (data.unknown) {
    const U = data.unknown, box = $("#u-plot"), out = $("#u-out"), T = $("#u-T"), K = $("#u-k"), P = $("#u-p"), ac = $("#u-ac");
    const finds = [0, 1, 2, 3, 5, 10, 20, 50, 100, 200, 500, 1000];
    const extra = Math.max(...$$("[data-k]").map(b => +b.dataset.k));
    if (!finds.includes(extra)) finds.push(extra);
    finds.sort((a, b) => a - b);
    T.min = 4; T.max = 9; T.step = 0.01; T.value = Math.log10(U.hours); K.min = 0; K.max = finds.length - 1; K.value = 0; P.min = 0.3; P.max = 1; P.step = 0.01;
    P.value = U.criteria[ac.value].power;
    function draw() {
      const c = U.criteria[ac.value], hours = Math.abs(+T.value - Math.log10(U.hours)) < 0.006 ? U.hours : 10 ** +T.value, k = finds[+K.value], power = +P.value;
      const part = n => RX1.poissonUpper(n, c.alpha) * c.h / power / c.A, value = part(k) / hours, need = part(k) / U.reserve;
      const h = 250, [s, w] = sheet(box, h, "Bound on the risk from unlisted conditions over hours driven"), L = 46, R = 12, Tp = 24, B = 38, y0 = -3, y1 = 3;
      const X = t => L + (Math.log10(t) - 4) / 5 * (w - L - R), Y = u => Tp + (y1 - Math.min(Math.max(Math.log10(u), y0), y1)) / (y1 - y0) * (h - Tp - B);
      el(s, "text", { class: "an", x: 2, y: 12 }, "bound U in units of A"); el(s, "text", { class: "an", x: w - R, y: h - 4, "text-anchor": "end" }, "hours driven (invented world)");
      [[1e-3, "0.001"], [1e-2, "0.01"], [1e-1, "0.1"], [1, "1"], [10, "10"], [100, "100"], [1e3, "1,000"]].forEach(([v, n]) => { el(s, "line", { class: "grid", x1: L, x2: w - R, y1: Y(v), y2: Y(v) }); el(s, "text", { x: L - 6, y: Y(v) + 4, "text-anchor": "end" }, n); });
      ["10⁴", "10⁵", "10⁶", "10⁷", "10⁸", "10⁹"].forEach((n, i) => el(s, "text", { x: X(10 ** (4 + i)), y: h - B + 18, "text-anchor": "middle" }, n));
      const line = (n, cls) => { const p = part(n), pts = []; for (let i = 0; i <= 50; i++) { const t = 10 ** (4 + i / 10), u = p / t; if (u <= 1e3 && u >= 1e-3) pts.push(X(t).toFixed(1) + "," + Y(u).toFixed(1)); } if (pts.length > 1) el(s, "path", { class: cls, d: "M" + pts.join("L") }); };
      if (k) line(0, "free");
      line(k, "cap");
      el(s, "line", { class: "lim", x1: L, x2: w - R, y1: Y(U.reserve), y2: Y(U.reserve) }); el(s, "text", { class: "name", x: w - R, y: Y(U.reserve) - 6, "text-anchor": "end" }, "reserve " + num(U.reserve) + " A");
      el(s, "circle", { class: "pt", cx: X(hours), cy: Y(value), r: 7 });
      $("#u-oT").textContent = ""; richText($("#u-oT"), num(hours) + " h"); $("#u-ok").textContent = num(k); $("#u-op").textContent = num(100 * power, 2) + " %";
      out.textContent = "";
      const b = document.createElement("b"), t = document.createElement("span");
      richText(b, `U = ${num(value, 2)} A, ${value > U.reserve ? "above" : "below"} the reserve. `);
      richText(t, `With ${k === 0 ? "no find" : k === 1 ? "one find" : num(k) + " finds"} the reserve needs ${num(need, 2)} h of driving, at real scale ${num(need * U.scale, 2)} h.` + (k ? " Dashed: no find." : ""));
      out.append(b, t);
      $$("[data-k]").forEach(x => x.setAttribute("aria-pressed", +x.dataset.k === k));
    }
    [T, K, P].forEach(x => x.addEventListener("input", draw));
    ac.addEventListener("input", () => { P.value = U.criteria[ac.value].power; draw(); });
    $$("[data-k]").forEach(b => b.addEventListener("click", () => { K.value = finds.indexOf(+b.dataset.k); T.value = Math.log10(U.hours); draw(); }));
    redraw(box, draw); draw();
  }
})();
