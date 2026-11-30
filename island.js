// The island: when something worth a glance happens, the apple between the hands sinks into a dark drop that springs
// out into a pill; tap it for more and for what you can do about it. When it's dealt with, the drop shrinks back
// into the apple. Idle, the deck looks exactly as it does without this file.
// Its own file and its own styles: the home page only loads it ("dynamic_island": false in settings.json turns it off).
// Sources, all real: the helper's live /events link (Claude Code and Codex hooks, Claude usage, the PC's Downloads
// folder, GitHub through gh), plus this deck's own calendar and timer, and whether the PC can be reached.
(function () {
  var D = window.DECK || {};
  // it grows out of the apple, so it lives only with the creation background (elsewhere the usage card fills the middle)
  if (D.island === false || (D.background || "galaxy") !== "creation" || !document.body) return;
  var K = "k=" + encodeURIComponent(D.key || "");

  var css = document.createElement("style");
  css.textContent = [
    ".isl-glow{position:absolute;left:0;top:0;width:560px;height:300px;margin:-150px 0 0 -280px;pointer-events:none;z-index:3;opacity:0;",
    "  background:radial-gradient(closest-side,rgba(var(--ga),.2),rgba(var(--ga),.06) 55%,rgba(var(--ga),0));transition:opacity .6s ease}",
    ".isl-glow.on{opacity:1}.isl-glow.breathe{animation:isl-breathe 2.8s ease-in-out infinite alternate}",
    "@keyframes isl-breathe{from{opacity:.55}to{opacity:1}}",
    ".isl{position:absolute;left:0;top:0;z-index:4;visibility:hidden;opacity:0;overflow:hidden;contain:layout style;",
    "  background:#000;border:1px solid rgba(255,255,255,.13);box-shadow:inset 0 1px 0 rgba(255,255,255,.07);",
    "  transition:opacity .22s ease;-webkit-tap-highlight-color:transparent;cursor:pointer}",
    ".isl.on{visibility:visible;opacity:1}",
    ".isl-v{position:absolute;left:50%;top:50%;opacity:0;pointer-events:none;color:#eef2f8;",
    "  transition:opacity .2s ease,transform .32s cubic-bezier(.2,.8,.2,1);will-change:opacity,transform}",
    ".isl-v.in{opacity:1;pointer-events:auto}",
    ".isl-c{width:max-content;max-width:292px;box-sizing:border-box;display:flex;align-items:center;gap:10px;height:60px;padding:0 15px 0 12px;white-space:nowrap}",
    ".isl-ic{flex:none;width:34px;height:34px;border-radius:50%;display:flex;align-items:center;justify-content:center;",
    "  color:rgb(var(--a));background:rgba(var(--a),.14)}",
    ".isl-ic svg{width:19px;height:19px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}",
    ".isl-ic img{width:30px;height:30px;border-radius:8px;object-fit:contain}",
    ".isl-ic.app{background:none}",
    ".isl-tx{display:flex;flex-direction:column;gap:2px;min-width:0;max-width:206px}",
    ".isl-tx b{font-size:15px;font-weight:500;letter-spacing:.005em;overflow:hidden;text-overflow:ellipsis}",
    ".isl-tx i{font-style:normal;font-size:12.5px;color:#8d96a8;overflow:hidden;text-overflow:ellipsis}",
    ".isl-tr{flex:none;margin-left:4px;min-width:10px;display:flex;justify-content:flex-end;align-items:center;",
    "  font-size:15px;font-weight:500;color:rgb(var(--a));font-variant-numeric:tabular-nums}",
    ".isl-tr svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}",
    ".isl-dot{position:relative;width:10px;height:10px;border-radius:50%;background:rgb(var(--a))}",
    ".isl-dot::after{content:'';position:absolute;inset:0;border-radius:50%;background:rgb(var(--a));animation:isl-dot 1.8s ease-out infinite}",
    "@keyframes isl-dot{from{transform:scale(1);opacity:.6}to{transform:scale(2.8);opacity:0}}",
    ".isl-ring{width:28px;height:28px;transform:rotate(-90deg)}",
    ".isl-ring circle{fill:none;stroke-width:3}",
    ".isl-x{width:288px;box-sizing:border-box;padding:18px 18px 16px;display:flex;flex-direction:column;gap:12px}",
    ".isl-hd{display:flex;align-items:center;gap:12px}",
    ".isl-hd .isl-ic{width:42px;height:42px}.isl-hd .isl-ic svg{width:22px;height:22px}.isl-hd .isl-ic img{width:36px;height:36px}",
    ".isl-hd .isl-tx{max-width:none;flex:1}",
    ".isl-hd .isl-tx b{font-size:16px;white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}",
    ".isl-hd .isl-tx i{white-space:nowrap}",
    ".isl-p{margin:0;font-size:13px;line-height:1.45;color:#a9b1c0;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}",
    ".isl-p:empty{display:none}",
    ".isl-bar{height:5px;border-radius:3px;background:rgba(255,255,255,.08);overflow:hidden}",
    ".isl-bar i{display:block;height:100%;border-radius:3px;background:rgb(var(--a))}",
    ".isl-act{display:flex;gap:8px;margin-top:2px}",
    ".isl-act button{flex:1;min-width:0;height:40px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:0 8px;border-radius:20px;font:500 14px Sora,'Segoe UI',sans-serif;color:#cfd6e2;",
    "  background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.08);transition:transform .12s ease,background .2s ease}",
    ".isl-act button.pri{flex:1.45;color:rgb(var(--a));background:rgba(var(--a),.15);border-color:rgba(var(--a),.32)}",
    ".isl-act button:active{transform:scale(.95)}",
    "body.isl-on .cre .apple{transform:scale(.55);opacity:0}",
    ".cre .apple{transition:transform .42s cubic-bezier(.3,0,.15,1),opacity .24s ease}",
    "body:not(.isl-on) .cre .apple{transition:transform .55s cubic-bezier(.2,.7,.2,1) .05s,opacity .4s ease .05s}",
    "@media (prefers-reduced-motion:reduce){.isl-v,.cre .apple,.isl,.isl-glow{transition-duration:.01s}.isl-dot::after,.isl-glow.breathe{animation:none}}"
  ].join("\n");
  document.head.appendChild(css);

  var glow = document.createElement("div"), shell = document.createElement("div");
  glow.className = "isl-glow"; shell.className = "isl";
  shell.setAttribute("role", "status"); shell.setAttribute("aria-live", "polite");
  document.body.appendChild(glow); document.body.appendChild(shell);
  var apple = document.getElementById("apple");

  // where it lives: centred on the apple, inside the gap between the key trays, the usage card and the bottom panels
  var calm = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  var cy = parseFloat(getComputedStyle(document.body).getPropertyValue("--cy")) || 400;
  var CX = 636, CY = cy + 4, ORB = 118;
  function bottomOf(sel) {  // layout units (not the Echo's zoomed screen units)
    var el = document.querySelector(sel), y = 0, e = el;
    if (!el || el.offsetParent === null) return null;
    for (; e && e !== document.body; e = e.offsetParent) y += e.offsetTop;
    return y + el.offsetHeight;
  }
  function band() {  // the free space above and below, with a little air
    var top = (bottomOf(".usage") || 268) + 12, clock = document.querySelector(".panel.clock");
    var bottom = clock ? clock.offsetTop - 12 : 536;
    return [top, bottom];
  }
  glow.style.left = CX + "px"; glow.style.top = CY + "px";

  // ---- springs: size, roundness and height position all move like one soft object; a new target mid-move keeps
  // the speed it already has, so one note morphing into the next never restarts or jerks
  function spring(v) { return { x: v, v: 0, to: v }; }
  var S = { w: spring(ORB), h: spring(ORB), r: spring(ORB / 2), y: spring(CY) }, feel = [300, 0.74], raf = 0, last = 0, settled = [];
  function aim(w, h, r, y, stiff, damp) {
    S.w.to = w; S.h.to = h; S.r.to = r; S.y.to = y == null ? CY : y;
    feel = [stiff || 300, damp || 0.74];
    if (calm) { for (var q in S) { S[q].x = S[q].to; S[q].v = 0; } draw(); return; }
    if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); }
  }
  function jump(w, h, r) { S.w.x = S.w.to = w; S.h.x = S.h.to = h; S.r.x = S.r.to = r; S.y.x = S.y.to = CY; S.w.v = S.h.v = S.r.v = S.y.v = 0; draw(); }
  function frame(t) {
    var dt = Math.max(0, Math.min(0.034, (t - last) / 1000)), k = feel[0], c = 2 * Math.sqrt(k) * feel[1], moving = false;
    last = t;
    for (var name in S) {
      var s = S[name];
      for (var i = 0; i < 4; i++) {  // small steps: stable at the Echo's uneven frame times
        s.v += (-k * (s.x - s.to) - c * s.v) * dt / 4; s.x += s.v * dt / 4;
      }
      if (Math.abs(s.x - s.to) > 0.2 || Math.abs(s.v) > 3) moving = true;
    }
    if (!moving) for (name in S) { S[name].x = S[name].to; S[name].v = 0; }
    draw();
    raf = moving ? requestAnimationFrame(frame) : 0;
    if (!moving) { var f = settled; settled = []; f.forEach(function (fn) { fn(); }); }
  }
  function draw() {
    var w = Math.max(0, S.w.x), h = Math.max(0, S.h.x), r = Math.min(Math.max(0, S.r.x), w / 2, h / 2);
    shell.style.width = w.toFixed(1) + "px"; shell.style.height = h.toFixed(1) + "px";
    shell.style.borderRadius = r.toFixed(1) + "px";
    shell.style.transform = "translate(" + (CX - w / 2).toFixed(1) + "px," + (S.y.x - h / 2).toFixed(1) + "px)";
  }
  function whenStill(fn) { if (raf) settled.push(fn); else fn(); }

  // ---- what a note looks like
  var ICONS = {
    check: '<path d="M5 12.5l4.2 4.2L19 7"/>',
    gauge: '<path d="M4.5 16a7.5 7.5 0 1 1 15 0"/><path d="M12 16l3.6-4.6"/>',
    down: '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14"/>',
    cal: '<rect x="4" y="5.5" width="16" height="14" rx="3"/><path d="M4 10h16M9 3.5v4M15 3.5v4"/>',
    timer: '<circle cx="12" cy="13.5" r="7"/><path d="M12 10v3.5l2.4 1.6M10 3h4"/>',
    branch: '<circle cx="7" cy="6" r="2.2"/><circle cx="7" cy="18" r="2.2"/><circle cx="17" cy="8" r="2.2"/><path d="M7 8.2v7.6M17 10.2c0 3.6-3.6 4.4-8.3 6.2"/>',
    off: '<path d="M3.5 3.5l17 17M8.6 16.4a4.8 4.8 0 0 1 6.8 0M5 12.8a9.6 9.6 0 0 1 4.6-2.5M14.6 10.3A9.6 9.6 0 0 1 19 12.8M2.5 9.3a14.5 14.5 0 0 1 4.4-2.8M10.4 5.4A14.5 14.5 0 0 1 21.5 9.3"/>',
    wifi: '<path d="M8.6 16.4a4.8 4.8 0 0 1 6.8 0M5 12.8a9.6 9.6 0 0 1 14 0M2.5 9.3a14.5 14.5 0 0 1 19 0"/>'
  };
  var COL = { claude: "217,119,87", amber: "242,184,75", red: "255,107,107", teal: "79,209,197", blue: "106,168,255",
              violet: "167,139,250", green: "95,212,154", ice: "176,196,255" };
  function svg(name) { return '<svg viewBox="0 0 24 24">' + ICONS[name] + "</svg>"; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function padIcon(id) {
    var P = window.PADS || {}, all = (P.left || []).concat(P.right || []);
    for (var i = 0; i < all.length; i++) if (all[i].id === id && all[i].icon) return '<img src="' + esc(all[i].icon) + '" alt="">';
    return "";
  }
  function ring(pct) {
    var c = 2 * Math.PI * 11, f = Math.max(0, Math.min(1, pct / 100));
    return '<svg class="isl-ring" viewBox="0 0 28 28"><circle cx="14" cy="14" r="11" stroke="rgba(255,255,255,.12)"/>' +
      '<circle cx="14" cy="14" r="11" stroke="currentColor" stroke-linecap="round" stroke-dasharray="' + (c * f).toFixed(1) + " " + c.toFixed(1) + '"/></svg>';
  }
  function clock(ms) { return new Date(ms).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); }
  function inText(ms) {
    var m = Math.max(0, Math.round(ms / 60000)), h = Math.floor(m / 60);
    return h ? h + " hr" + (m % 60 ? " " + (m % 60) + " min" : "") : m + " min";
  }
  function size(b) { return b < 1e6 ? Math.max(1, Math.round(b / 1e3)) + " KB" : b < 1e9 ? (b / 1e6).toFixed(b < 1e7 ? 1 : 0) + " MB" : (b / 1e9).toFixed(1) + " GB"; }
  function post(path) {
    var stop = new AbortController(); setTimeout(function () { stop.abort(); }, 5000);
    return fetch(D.pc + path + (path.indexOf("?") < 0 ? "?" : "&") + K, { method: "POST", signal: stop.signal }).catch(function () {});
  }

  // a note: key (one note per key: a newer one replaces it), pri (higher shows first), sticky (stays until dealt
  // with), life (ms in the pill before it lets go), a = accent, icon, title, sub, trail, text, bar, acts
  function fromEvent(e) {
    var id = e.id || e.n, at = e.at ? e.at * 1000 : Date.now(), who = "app:" + (e.app || "") + ":" + (e.session || "");
    var app = e.app || "", isClaude = app === "claude" || app === "terminal";
    var open = { label: "Open " + (app === "terminal" ? "Terminal" : e.label || "app"), pri: true, run: function () { return post("/run/" + encodeURIComponent(app)); } };
    if (e.kind === "ping") return { key: who, app: app, pri: 2, life: 8000, a: isClaude ? COL.claude : COL.ice,
      icon: padIcon(app) || svg("check"), appIcon: !!padIcon(app), title: e.label + " wants you", sub: e.project || "On your PC",
      trail: '<span class="isl-dot"></span>', text: "At " + clock(at) + ".", acts: [open] };
    if (e.kind === "done") return { key: who, app: app, pri: 2, life: 8000, a: isClaude ? COL.claude : COL.ice,
      icon: padIcon(app) || svg("check"), appIcon: !!padIcon(app), title: e.label + " finished", sub: e.project || "Task complete",
      trail: svg("check"), text: "Finished at " + clock(at) + (e.project ? " in " + e.project : "") + ".", acts: [open] };
    if (e.kind === "ask") {
      var msg = String(e.msg || "").replace(/^(Claude|Codex)\s+needs your\s+/i, "").replace(/^\w/, function (c) { return c.toUpperCase(); });
      return { key: who, app: app, pri: 4, sticky: true, a: COL.amber, icon: padIcon(app) || svg("check"), appIcon: !!padIcon(app),
        title: e.label + " needs you", sub: msg || e.project || "Waiting for you", trail: '<span class="isl-dot"></span>',
        text: "Asked at " + clock(at) + (e.project ? " in " + e.project : "") + ". Answer it in " + (app === "terminal" ? "Terminal" : e.label) + ".", acts: [open], later: true };
    }
    if (e.kind === "usage" || e.kind === "reset") {
      var full = e.percent >= 100, reset = e.kind === "reset", until = Date.parse(e.resets_at || "");
      return { key: "usage:" + e.limit, pri: full ? 3 : reset ? 1 : 3, life: 10000, a: reset ? COL.green : full ? COL.red : COL.amber,
        icon: svg(reset ? "check" : "gauge"), title: e.limit + (reset ? " limit reset" : full ? " limit reached" : " limit at " + e.percent + "%"),
        sub: reset ? "Back to " + e.percent + "%" : until ? "Resets " + clock(until) : "Claude usage", trail: reset ? svg("check") : ring(e.percent),
        bar: e.percent, text: until && !reset ? "Resets in " + inText(until - Date.now()) + "." : "",
        acts: [{ label: "View usage", pri: true, run: function () { location.href = "usage.html"; } }] };
    }
    if (e.kind === "download") return { key: "dl:" + id, pri: 1, life: 8000, a: COL.teal, icon: svg("down"), title: "Download finished",
      sub: e.name, trail: '<span style="font-size:12.5px;color:#8d96a8">' + size(e.size || 0) + "</span>", text: e.name,
      acts: [{ label: "Show on PC", pri: true, run: function () { return post("/island/open?id=" + encodeURIComponent(id)); } }] };
    if (e.kind === "github") return { key: "gh:" + id, pri: 2, life: 9000, a: COL.violet, icon: svg("branch"), title: e.what || "GitHub",
      sub: String(e.repo || "").split("/").pop(), text: e.title + (e.repo ? " · " + e.repo : ""),
      acts: [{ label: "Open on PC", pri: true, run: function () { return post("/island/open?id=" + encodeURIComponent(id)); } }] };
    return null;
  }

  // ---- the notes and the one on show
  var notes = [], cur = null, mode = "idle", views = null, until = 0, touched = 0, phase = 0;
  var kept = {};  // the PC's notes not yet dealt with, by id: kept across pages, so leaving the home page loses none
  try { kept = JSON.parse(localStorage.getItem("deckIslandNotes") || "{}") || {}; } catch (e) {}
  function keep() { try { localStorage.setItem("deckIslandNotes", JSON.stringify(kept)); } catch (e) {} }
  function best() {
    return notes.slice().sort(function (a, b) { return b.pri - a.pri || b.t - a.t; })[0] || null;
  }
  function add(n, hold) {
    if (!n) return;
    n.t = n.t || Date.now();
    if (n.raw) { kept[n.raw.id || n.raw.n] = n.raw; keep(); }
    for (var i = notes.length - 1; i >= 0; i--) if (notes[i].key === n.key) {
      if (notes[i].raw) { delete kept[notes[i].raw.id || notes[i].raw.n]; keep(); }
      if (notes[i] === cur) { notes[i] = n; cur = null; show(n); return; }  // the same thing again: refresh in place
      notes.splice(i, 1);
    }
    notes.push(n);
    if (!hold) pick();
  }
  function drop(n) {
    var i = notes.indexOf(n);
    if (i >= 0) notes.splice(i, 1);
    if (n.raw) { delete kept[n.raw.id || n.raw.n]; keep(); }
    if (n === cur) { cur = null; pick(true); }
  }
  function pick(force) {
    var b = best();
    if (!b) { if (mode !== "idle") sink(); return; }
    if (b === cur) return;
    // a newer note waits while you're reading one, unless it's urgent; in the pill, the more important one goes first
    if (cur && !force && ((mode === "expanded" && b.pri < 4) || b.pri < cur.pri)) return;
    show(b);
  }

  function build(n) {
    var c = document.createElement("div"), x = document.createElement("div");
    c.className = "isl-v isl-c"; x.className = "isl-v isl-x";
    var icon = '<span class="isl-ic' + (n.appIcon ? " app" : "") + '">' + n.icon + "</span>";
    c.innerHTML = icon + '<span class="isl-tx"><b>' + esc(n.title) + "</b><i>" + esc(n.sub) + '</i></span><span class="isl-tr">' + (n.trail || "") + "</span>";
    x.innerHTML = '<div class="isl-hd">' + icon + '<span class="isl-tx"><b>' + esc(n.title) + "</b><i>" + esc(n.sub) + "</i></span></div>" +
      (n.bar != null ? '<div class="isl-bar"><i style="width:' + Math.min(100, n.bar) + '%"></i></div>' : "") +
      '<p class="isl-p">' + esc(n.text || "") + '</p><div class="isl-act"></div>';
    var act = x.querySelector(".isl-act");
    (n.acts || []).concat([{ label: n.later ? "Later" : "Dismiss" }]).forEach(function (a) {
      var b = document.createElement("button");
      b.textContent = a.label; if (a.pri) b.className = "pri";
      b.onclick = function (ev) {
        ev.stopPropagation();
        var r = a.run && a.run();
        if (r && r.then) r.then(function (res) { if (!res || !res.ok) add(failed()); });
        if (!a.run && n.gone) n.gone();  // Dismiss / Later: don't bring it back
        if (mode === "expanded") mode = "compact";
        drop(n);
      };
      act.appendChild(b);
    });
    [c, x].forEach(function (v) { v.style.setProperty("--a", n.a); v.style.transform = place(v, 0.94, 6); shell.appendChild(v); });
    return { c: c, x: x };
  }
  function failed() {
    return { key: "failed", pri: 2, life: 4000, a: COL.red, icon: svg("off"), title: "Didn't work", sub: "The PC couldn't do that", text: "" };
  }
  function place(v, scale, dy) { return "translate(-50%,-50%) translateY(" + (dy || 0) + "px) scale(" + (scale || 1) + ")"; }
  function reveal(v, on, delay, dy) {
    v.style.transitionDelay = (delay || 0) + "ms";
    v.style.transitionDuration = on ? "" : ".12s,.26s";  // what leaves goes quickly, so two never overlap
    v.classList.toggle("in", on);
    v.style.transform = place(v, on ? 1 : 0.94, on ? 0 : dy || 0);
  }
  function retire(v) {
    reveal(v, false, 0, -6);
    setTimeout(function () { if (v.parentNode) v.parentNode.removeChild(v); }, 380);
  }
  function compactSize(v) { return [Math.max(204, Math.min(292, v.offsetWidth)), 60]; }
  function expandedSize(v) {
    var b = band(), h = Math.min(v.offsetHeight, b[1] - b[0]), y = Math.min(Math.max(CY, b[0] + h / 2), b[1] - h / 2);
    return [288, h, y];
  }
  function tint(n) {
    glow.style.setProperty("--ga", n.a);
    glow.classList.add("on"); glow.classList.toggle("breathe", !!n.sticky && n.pri >= 4);
  }

  function show(n) {
    var old = views, wasIdle = mode === "idle";
    if (cur && !cur.sticky && until) cur.left = Math.max(2500, until - Date.now());  // pushed aside: keeps its time left
    cur = n; views = build(n); until = n.sticky ? 0 : Date.now() + (n.left || n.life);
    tint(n);
    shell.setAttribute("aria-label", n.title + ". " + n.sub);
    if (old) { retire(old.c); retire(old.x); }
    if (wasIdle) rise();
    if (mode === "expanded") {
      var e = expandedSize(views.x);
      aim(e[0], e[1], 30, e[2], 280, 0.8);
      reveal(views.x, true, 120, 6);
    } else {
      mode = "compact";
      var s = compactSize(views.c);
      if (wasIdle && !calm) setTimeout(function () { if (cur === n && mode === "compact") aim(s[0], s[1], 30, CY, 260, 0.72); }, 170);
      else aim(s[0], s[1], 30, CY, 300, 0.76);
      reveal(views.c, true, wasIdle ? 300 : 110, 6);
    }
  }
  function rise() {  // the apple sinks and a dark drop takes its place
    var my = ++phase;
    jump(ORB, ORB, ORB / 2);
    shell.classList.add("on");
    document.body.classList.add("isl-on");
    setTimeout(function () { if (my === phase && mode !== "idle" && apple) apple.pause(); }, 520);  // nothing to see: no decoding
  }
  function sink() {  // back into the apple
    var v = views;
    phase++;
    mode = "idle"; cur = null; views = null;
    glow.classList.remove("on", "breathe");
    if (v) { retire(v.c); retire(v.x); }
    aim(ORB, ORB, ORB / 2, CY, 340, 0.9);
    if (apple && apple.play) apple.play().catch(function () {});  // running again before it shows
    setTimeout(function () {
      if (mode !== "idle") return;  // something new came meanwhile
      document.body.classList.remove("isl-on");
      shell.classList.remove("on");
    }, 260);
  }
  function expand() {
    if (!cur || mode !== "compact") return;
    mode = "expanded"; touched = Date.now();
    var e = expandedSize(views.x);
    reveal(views.c, false, 0, -4);
    reveal(views.x, true, 110, 8);
    aim(e[0], e[1], 30, e[2], 260, 0.78);
  }
  function fold() {
    if (mode !== "expanded" || !cur) return;
    mode = "compact";
    var s = compactSize(views.c);
    reveal(views.x, false, 0, 6);
    reveal(views.c, true, 120, -4);
    aim(s[0], s[1], 30, CY, 320, 0.82);
    if (!cur.sticky) until = Math.max(until, Date.now() + 3000);
    pick();  // something more important may have waited while it was open
  }

  shell.addEventListener("click", function () { if (mode === "compact") expand(); else if (mode === "expanded") fold(); });
  document.addEventListener("pointerdown", function (e) {  // a tap anywhere else folds it (and still does its own thing)
    if (mode === "expanded" && !shell.contains(e.target)) fold();
    else if (mode === "expanded") touched = Date.now();
  }, true);
  if (apple) apple.addEventListener("play", function () {  // the page wakes the apple on any touch: keep it resting
    if (document.body.classList.contains("isl-on") && mode !== "idle") apple.pause();
  });

  // ---- the deck's own sources: the timer's last minute, calendar events about to start, the PC out of reach
  var calHidden = {}, timerHidden = 0, pcDown = 0, pcNote = null, probing = false;
  try { calHidden = JSON.parse(localStorage.getItem("deckIslandCal") || "{}") || {}; } catch (e) {}
  for (var ck in calHidden) if (Date.now() - calHidden[ck] > 86400000) delete calHidden[ck];
  function local() {
    var now = Date.now(), A = window.Alarm && window.Alarm.S, i;
    var tn = null;
    for (i = 0; i < notes.length; i++) if (notes[i].key === "timer") tn = notes[i];
    if (A && A.tEnd && A.tEnd - now <= 60000 && A.tEnd > now && A.tEnd !== timerHidden) {
      var left = Math.ceil((A.tEnd - now) / 1000), txt = left >= 60 ? "1:00" : "0:" + ("0" + left).slice(-2), end = A.tEnd;
      if (!tn) add({ key: "timer", pri: 3, sticky: true, a: COL.amber, icon: svg("timer"), title: "Timer", sub: "Almost done",
        trail: txt, text: "Rings at " + clock(A.tEnd) + ".", live: true, gone: function () { timerHidden = end; }, acts: [{ label: "Open timer", pri: true, run: function () { location.href = "timer.html"; } }] });
      else if (tn === cur && views) live(views, txt);
    } else if (tn) drop(tn);
    // calendar: an event with a time (not all-day) starting within 15 minutes, shown once
    var list = [];
    try { list = JSON.parse(localStorage.getItem("deckEvents") || "[]"); } catch (e) {}
    list.forEach(function (ev) {
      if (ev.allDay || !ev.at) return;
      var k = "cal:" + ev.at + ":" + ev.title, left = ev.at - now;
      var cn = null;
      for (var j = 0; j < notes.length; j++) if (notes[j].key === k) cn = notes[j];
      if (left > 15 * 60000 || left < -60000) { if (cn) drop(cn); return; }
      var label = left > 30000 ? Math.ceil(left / 60000) + " min" : "Now";
      if (!cn && !calHidden[k]) {
        add({ key: k, pri: 2, sticky: true, a: COL.blue, icon: svg("cal"), title: ev.title || "Event", sub: clock(ev.at),
          trail: label, text: "Starts at " + clock(ev.at) + ".", live: true,
          gone: function () { calHidden[k] = Date.now(); try { localStorage.setItem("deckIslandCal", JSON.stringify(calHidden)); } catch (e) {} },
          acts: [{ label: "Open calendar", pri: true, run: function () { location.href = "calendar.html"; } }] });
      } else if (cn && cn === cur && views) live(views, label);
    });
    if (pcDown && now - pcDown > 20000 && !pcNote && !probing) {
      probing = true;
      var stop = new AbortController(); setTimeout(function () { stop.abort(); }, 4000);
      fetch(D.pc + "/usage?" + K, { signal: stop.signal }).then(function (r) { return r.ok; }, function () { return false; }).then(function (up) {
        probing = false;
        if (!pcDown || pcNote) return;
        if (up) { pcDown = Date.now(); return; }  // the PC is fine; only the island's link is down, and it keeps retrying
        pcNote = { key: "pc", pri: 5, sticky: true, a: COL.red, icon: svg("off"), title: "Can't reach your PC",
        sub: "Is it asleep?", text: "The PC pads, music and usage come back on their own when it's reachable." };
        add(pcNote);
      });
    }
    // a note in the pill lets go when its time is up (not while you're reading it)
    if (cur && mode === "compact" && until && now > until) drop(cur);
    notes.slice().forEach(function (n) { if (n !== cur && !n.sticky && now - n.t > 120000) drop(n); });
    if (cur && mode === "expanded" && now - touched > 15000) fold();
  }
  function live(v, txt) {
    var tr = v.c.querySelector(".isl-tr");
    if (tr && tr.textContent !== txt) tr.textContent = txt;
  }
  setInterval(local, 500);

  // ---- the PC's events
  if (D.pc && window.EventSource) {
    var es = null, heard = Date.now(), wait = 3000, inbox = [];
    var connect = function () {
      if (es) es.close();
      var since = "";
      try { since = localStorage.getItem("deckIslandSeen") || ""; } catch (e) {}
      es = new EventSource(D.pc + "/events?" + K + (since ? "&since=" + encodeURIComponent(since) : ""));
      es.onopen = function () {
        heard = Date.now(); wait = 3000;
        if (pcDown) {
          pcDown = 0;
          if (pcNote) {
            drop(pcNote); pcNote = null;
            add({ key: "pc", pri: 1, life: 3000, a: COL.green, icon: svg("wifi"), title: "PC connected again", sub: "All live again", text: "" });
          }
        }
      };
      es.onerror = function () {
        if (!pcDown) pcDown = Date.now();
        if (es.readyState === 2) { var was = es; setTimeout(function () { if (es === was) connect(); }, wait); wait = Math.min(wait * 2, 60000); }
      };
      es.addEventListener("beat", function () { heard = Date.now(); });
      es.onmessage = function (m) {
        heard = Date.now();
        try { localStorage.setItem("deckIslandSeen", m.lastEventId); } catch (e) {}
        var e;
        try { e = JSON.parse(m.data); } catch (x) { return; }
        inbox.push(e);
        if (inbox.length === 1) setTimeout(takeIn, 30);
      };
    };
    var takeIn = function () {
      var batch = inbox; inbox = [];
      batch.forEach(function (e) {
        if (e.kind === "seen") {  // you opened that app on the PC: its notes have done their job
          notes.slice().forEach(function (n) { if (n.app === e.app) { notes.splice(notes.indexOf(n), 1); if (n.raw) delete kept[n.raw.id || n.raw.n]; } });
          keep();
          if (cur && notes.indexOf(cur) < 0) cur = null;
        } else add(asNote(e), true);
      });
      pick(!cur);
    };
    // notes left from before this page opened (another page was showing): back, if they still matter
    for (var kid in kept) {
      var ke = kept[kid], age = Date.now() - (ke.at || 0) * 1000;
      if (age < (ke.kind === "ask" ? 6 * 3600000 : 120000)) add(asNote(ke), true); else delete kept[kid];
    }
    keep();
    setTimeout(function () { pick(); }, 400);
    connect();
    pcDown = Date.now();  // until the link opens
    setInterval(function () {  // a link that went quiet (Wi-Fi dropped without a word): start again
      if (Date.now() - heard > 60000) { heard = Date.now(); if (!pcDown) pcDown = Date.now(); connect(); }
    }, 5000);
  }

  function asNote(e) { var n = fromEvent(e); if (n) { n.raw = e; n.t = (e.at || 0) * 1000 || Date.now(); } return n; }
  window.Island = { push: function (e) { add(e.key ? e : asNote(e)); }, notes: function () { return notes; } };
})();
