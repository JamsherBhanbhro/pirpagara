"""Builds pirpagara/static/i18n.js from base_sd.js (earlier preview phrases), new.json (added phrases) and patterns.js."""
import json, os
H = os.path.dirname(os.path.abspath(__file__))
base = open(os.path.join(H, 'base_sd.js'), encoding='utf-8').read()
new = json.load(open(os.path.join(H, 'new.json'), encoding='utf-8')) if os.path.exists(os.path.join(H, 'new.json')) else {}
pat = open(os.path.join(H, 'patterns.js'), encoding='utf-8').read() if os.path.exists(os.path.join(H, 'patterns.js')) else ''
js = '''"use strict";
/* English <-> Sindhi interface translation. Whole phrases are translated in the browser; names and text that people enter stay as typed. */
window.I18N = (() => {
  const SD = %s;
  Object.assign(SD, %s);
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const tt = x => (own(SD, x) ? SD[x] : x);
  const PAT = [
%s
  ];
  let lang = localStorage.getItem("lang") === "sd" ? "sd" : "en";
  const orig = new WeakMap();
  const t = s => {
    if (lang !== "sd" || !s) return s;
    const core = s.trim();
    if (!core) return s;
    const i = s.indexOf(core), lead = s.slice(0, i), trail = s.slice(i + core.length);
    if (own(SD, core)) return lead + SD[core] + trail;
    for (const [re, fn] of PAT) { const m = core.match(re); if (m) return lead + fn(...m) + trail; }
    return s;
  };
  function apply() {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      const p = n.parentNode;
      if (!p || (p.closest && p.closest("script,#lang,[data-notr]"))) continue;
      const o = orig.has(n) ? orig.get(n) : n.nodeValue;
      orig.set(n, o);
      if (p.tagName === "OPTION" && !p.hasAttribute("value")) p.setAttribute("value", o.trim()); // keep the English value the server expects
      const v = t(o);
      if (n.nodeValue !== v) n.nodeValue = v;
    }
    document.querySelectorAll("[placeholder],[title]").forEach(e => {
      for (const a of ["placeholder", "title"]) if (e.hasAttribute(a)) {
        const k = "o" + a; if (e.dataset[k] === undefined) e.dataset[k] = e.getAttribute(a);
        e.setAttribute(a, t(e.dataset[k]));
      }
    });
  }
  let queued = false;
  const schedule = () => { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; apply(); }); };
  function set(l) {
    lang = l === "sd" ? "sd" : "en";
    try { localStorage.setItem("lang", lang); } catch (e) { /* storage blocked */ }
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "sd" ? "rtl" : "ltr";
    const sel = document.getElementById("lang"); if (sel) sel.value = lang;
    apply();
  }
  document.addEventListener("DOMContentLoaded", () => {
    new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
    const sel = document.getElementById("lang");
    if (sel) sel.addEventListener("change", () => set(sel.value));
    set(lang);
  });
  return { t, set, get lang() { return lang; }, apply };
})();
''' % (base, json.dumps(new, ensure_ascii=False, indent=0), pat)
open(os.path.join(H, '..', 'static', 'i18n.js'), 'w', encoding='utf-8').write(js)
print('built', len(js), 'bytes;', len(new), 'new phrases')
