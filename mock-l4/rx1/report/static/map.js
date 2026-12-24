/* Map page: the line through the chosen routes, filters, search, opening a route from a link. */
(function () {
  "use strict";
  const $ = s => document.querySelector(s), $$ = (s, r) => [...(r || document).querySelectorAll(s)];
  const line = $("#line"), net = $(".net");

  function draw() {
    const o = net.getBoundingClientRect(), at = e => { const r = e.getBoundingClientRect(); return { x: r.left - o.left + r.width / 2, t: r.top - o.top, b: r.bottom - o.top, y: (r.top + r.bottom) / 2 - o.top }; };
    line.textContent = "";
    const add = d => { const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", d); line.append(p); };
    let last = null;
    $$(".stop").forEach(row => {
      const used = $$(".chip.used", row).map(at);
      if (!used.length) return;
      if (last) { const a = last, b = used[0], m = (a.b + b.t) / 2; add(`M${a.x},${a.b - 4}C${a.x},${m + 6} ${b.x},${m - 6} ${b.x},${b.t + 4}`); }
      for (let i = 1; i < used.length; i++) add(`M${used[i - 1].x},${used[i - 1].y}L${used[i].x},${used[i].y}`);
      last = used[used.length - 1];
    });
  }
  new ResizeObserver(draw).observe(net);
  if (document.fonts) document.fonts.ready.then(draw);

  const cards = $$(".route"), chips = new Map($$(".chip[data-key]").map(c => [c.dataset.key, c]));
  const text = new Map([...cards, ...$$(".contra")].map(c => [c, c.textContent.toLowerCase()]));
  const q = $("#q"), clause = $("#clause"), run = $("#run"), valid = $("#valid"), used = $("#used"), hits = $("#hits"), clear = $("#clear");
  function filter() {
    const words = q.value.toLowerCase().split(/\s+/).filter(Boolean), plain = !words.length && !clause.value && !run.checked && !valid.checked && !used.checked;
    const has = c => words.every(w => text.get(c).includes(w));
    let n = 0;
    cards.forEach(c => {
      const d = c.dataset, head = c.parentElement.querySelector("h2").textContent.toLowerCase();
      const ok = (has(c) || words.length && words.every(w => head.includes(w))) && (!clause.value || d.clause.split(" ").includes(clause.value)) && (!run.checked || d.run === "1") && (!valid.checked || d.bound === "valid") && (!used.checked || d.used === "1");
      c.hidden = !ok; chips.get(d.key).classList.toggle("dim", !ok); n += ok;
    });
    $$(".step").forEach(s => { s.hidden = !$$(".route", s).some(c => !c.hidden); });
    $$(".stop").forEach(s => s.classList.toggle("dim", !$$(".chip[data-key]", s).some(c => !c.classList.contains("dim"))));
    let k = 0;
    $$(".contra").forEach(c => { const ok = has(c); c.hidden = !ok; k += ok; });
    $("#nothing").hidden = n > 0;
    hits.textContent = plain ? "" : `${n} of ${cards.length} routes` + (words.length ? `, ${k} contradiction${k === 1 ? "" : "s"}` : "");
    clear.hidden = plain;
  }
  [q, clause, run, valid, used].forEach(e => e.addEventListener("input", filter));
  clear.addEventListener("click", () => { q.value = ""; clause.value = ""; run.checked = valid.checked = used.checked = false; filter(); q.focus(); });

  function open() {
    let e = null;
    try { e = document.getElementById(decodeURIComponent(location.hash.slice(1))); } catch (x) { return; }
    if (e && e.matches(".route")) { if (e.hidden) clear.click(); e.open = true; e.scrollIntoView(); }
  }
  addEventListener("hashchange", open); open();
  document.addEventListener("click", e => { const a = e.target.closest(".chip[data-key]"); if (a && a.hash === location.hash) open(); });
})();
