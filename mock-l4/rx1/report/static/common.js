/* Shared by both pages: where a number comes from, light and dark, current section, switches. */
(function () {
  "use strict";
  const $ = (s, r) => (r || document).querySelector(s), $$ = (s, r) => [...(r || document).querySelectorAll(s)];
  const numbers = JSON.parse($("#numbers").textContent), pop = $("#pop");

  /* text with powers of ten: few fonts have all raised digits */
  const RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹";
  window.richText = (node, text) => text.split(/(?<=10)([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)/).forEach((part, i) => {
    if (i % 2) { const s = document.createElement("sup"); s.textContent = [...part].map(c => c === "⁻" ? "−" : RAISED.indexOf(c)).join(""); node.append(s); } else node.append(part);
  });

  function openPop(el) {
    const d = numbers[+el.dataset.n];
    pop.textContent = "";
    const b = document.createElement("b");
    richText(b, (el.dataset.what ? el.dataset.what + ": " : "") + d.t);
    pop.append(b);
    const files = {};
    d.r.forEach(([f, p]) => { (files[f] = files[f] || []).push(p.map(k => /^[0-9a-f]{64}$/.test(k) ? k.slice(0, 8) + "…" : /^match: /.test(k) ? "in the text" : k).join(" › ")); });
    Object.entries(files).forEach(([f, p]) => {
      const s = document.createElement("span");
      s.textContent = f.replace("mock-l4/", "") + ": " + p.slice(0, 3).join(", ") + (p.length > 3 ? " and " + (p.length - 3) + " more" : "");
      pop.append(s);
    });
    if (d.x !== "r0") { const s = document.createElement("span"); s.textContent = "computed: " + (d.x.length > 90 ? d.x.slice(0, 90) + "…" : d.x); pop.append(s); }
    pop.hidden = false;
    const r = el.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    pop.style.left = Math.min(Math.max(12, r.left + r.width / 2 - w / 2), document.documentElement.clientWidth - w - 12) + "px";
    pop.style.top = (r.top - h - 10 > 56 ? r.top - h - 10 : r.bottom + 10) + "px";
  }
  const close = () => { pop.hidden = true; };
  document.addEventListener("pointerover", e => { const el = e.target.closest("[data-n]"); if (e.pointerType === "mouse") el ? openPop(el) : close(); });
  document.addEventListener("click", e => { const el = e.target.closest("[data-n]"); el ? openPop(el) : close(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  document.addEventListener("scroll", close, { passive: true });

  $("#theme").addEventListener("click", () => {
    const root = document.documentElement, dark = getComputedStyle(root).colorScheme === "dark";
    root.dataset.theme = dark ? "light" : "dark";
  });

  const links = new Map($$(".bar a").map(a => [a.getAttribute("href").slice(1), a]));
  const targets = [...links.keys()].map(id => document.getElementById(id)).filter(Boolean);
  function here() {
    let now = targets[0];
    targets.forEach(t => { if (t.getBoundingClientRect().top < innerHeight * 0.35) now = t; });
    links.forEach((a, id) => {
      const on = now && id === now.id;
      if (on && !a.hasAttribute("aria-current")) { a.setAttribute("aria-current", "true"); const box = a.parentElement; box.scrollLeft = a.offsetLeft - box.clientWidth / 2; }
      if (!on) a.removeAttribute("aria-current");
    });
  }
  addEventListener("scroll", here, { passive: true }); addEventListener("resize", here); here();

  /* a group of buttons that shows one of several panels: data-switch=group, data-to=panel id */
  $$("[data-switch]").forEach(box => {
    const buttons = $$("button[data-to]", box);
    const choose = b => buttons.forEach(x => { x.setAttribute("aria-pressed", x === b); const p = document.getElementById(x.dataset.to); if (p) p.hidden = x !== b; });
    buttons.forEach(b => b.addEventListener("click", () => choose(b)));
    choose(buttons.find(b => b.getAttribute("aria-pressed") === "true") || buttons[0]);
  });
})();
