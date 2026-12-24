/* Learning record: search, filters, opening an entry from a link, and one question at a time. */
(function () {
  "use strict";
  const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const cards = $$(".entry"), text = new Map(cards.map(c => [c, c.textContent.toLowerCase()]));
  const q = $("#f-q"), pick = { clause: $("#f-clause"), kind: $("#f-kind"), found: $("#f-found"), step: $("#f-step") };
  const hits = $("#hits"), clear = $("#f-clear"), test = $("#test"), list = $("#list"), next = $("#next"), section = $("#entries");
  let quiz = false, order = [];

  function fits() {
    const words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
    return cards.filter(c => words.every(w => text.get(c).includes(w)) && Object.entries(pick).every(([k, s]) => !s.value || c.dataset[k].split("|").includes(s.value)));
  }
  const filtered = () => q.value.trim() !== "" || Object.values(pick).some(s => s.value);

  function show() {
    const ok = fits(), set = new Set(ok);
    if (quiz) {
      order = ok.map(c => [Math.random(), c]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
      ask();
    } else cards.forEach(c => { c.hidden = !set.has(c); });
    hits.textContent = `${ok.length} of ${cards.length} entries`;
    clear.hidden = !filtered();
    $("#none").hidden = ok.length > 0;
    $("#again").hidden = !quiz || ok.length < 2;
    $$("[data-set=clause]").forEach(a => a.dataset.value === pick.clause.value ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
  }
  function ask() {                                           /* the next question; after the last one they start again */
    const now = order.shift();
    if (now) order.push(now);
    cards.forEach(c => { c.hidden = c !== now; if (c === now) c.open = false; });
  }
  function setQuiz(on) {
    quiz = on;
    test.setAttribute("aria-pressed", on);
    test.textContent = on ? "Back to all entries" : "Test yourself";
    list.classList.toggle("quiz", on);
    cards.forEach(c => { c.open = false; });
    show();
  }
  function reset() { q.value = ""; Object.values(pick).forEach(s => { s.value = ""; }); }

  [q, ...Object.values(pick)].forEach(e => e.addEventListener("input", show));
  clear.addEventListener("click", () => { reset(); show(); q.focus(); });
  test.addEventListener("click", () => setQuiz(!quiz));
  next.addEventListener("click", () => { ask(); list.scrollIntoView({ block: "center" }); });

  function choose(key, value) {                              /* a clause or a finder from the pictures above */
    reset();
    pick[key].value = value;
    if (quiz) setQuiz(false); else show();
    section.scrollIntoView();
  }
  function go() {                                            /* #J-024 opens an entry, #clause-11 filters */
    const e = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (!e) return;
    if (e.matches(".entry")) {
      if (quiz) setQuiz(false);
      if (e.hidden) { reset(); show(); }
      e.open = true;
      e.scrollIntoView();
    } else if (e.dataset.set) choose(e.dataset.set, e.dataset.value);
  }
  document.addEventListener("click", ev => {
    const a = ev.target.closest("a[href^='#']");
    if (!a) return;
    if (a.dataset.set && a.hash === "#entries") { ev.preventDefault(); choose(a.dataset.set, a.dataset.value); }
    else if (a.hash === location.hash) go();                 /* no hashchange for the same link */
  });
  addEventListener("hashchange", go);
  show();
  go();
})();
