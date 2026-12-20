/* Himanshu Joshi: portfolio v3, the home page.
   1. the stage: a hero on a retro monitor. Scrolling pulls the camera back, then pushes into the screen, which shows the live playables
   2. the 3D glass monogram in the hero (three.js)
   3. the playables on tilted phone screens (only the one in front is ever running)
   4. the mini-project coverflow, and 5. the book. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var clamp = function (v, a, b) { return v < a ? a : v > b ? b : v; };
  var ease = function (t) { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };
  var HJ = window.HJ || {};
  var Sfx = HJ.Sfx || { tick: function () {}, blip: function () {}, whoosh: function () {}, flip: function () {}, glitch: function () {} };
  var SANDBOX = HJ.SANDBOX || "allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals allow-pointer-lock allow-forms";
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  var stage = $("#stage");
  var monitor = $("#monitor"), room = $(".room"), heroScene = $("#sceneHero"), workScene = $("#sceneWork");
  var phones = $$(".phone"), listBtns = $$("#wList button"), N = phones.length;

  /* ---------------------------------------------------------------------------------------------------------------
     the scroll stage
     the screen is as big as the window; "pulling back" shrinks the whole monitor so its body and the room show up.
     lengths are in screen heights (vh): hold, pull back, rest, push in, then the time spent browsing the playables */
  var SEG = { hold: 70, pull: 110, rest: 45, push: 90 };
  var browse = Math.max(160, N * 22);
  var vw = 0, vh = 0, fit = 0.6, top = 0;
  var state = { scene: "hero", idx: -1, playing: false, modal: false };

  function measure() {
    vw = innerWidth; vh = innerHeight;
    var vmin = Math.min(vw, vh) / 100;
    fit = Math.min(0.72 * vh / (vh + 36 * vmin), 0.84 * vw / (vw + 14 * vmin));
    top = stage.getBoundingClientRect().top + scrollY;
    stage.style.setProperty("--stage-vh", 100 + SEG.hold + SEG.pull + SEG.rest + SEG.push + (N ? browse : 40));
  }

  function setScene(name) {
    if (state.scene === name) return;
    state.scene = name;
    heroScene.classList.toggle("is-on", name === "hero");
    workScene.classList.toggle("is-on", name === "work");
    monitor.classList.remove("is-glitch"); void monitor.offsetWidth; monitor.classList.add("is-glitch");
    Sfx.glitch();
    if (name === "hero") { stopPlaying(); unmountAll(); glass && glass.start(); } else { glass && glass.stop(); setActive(Math.max(0, state.idx), true); }
  }

  var ticking = false;
  function frame() {
    ticking = false;
    var x = (scrollY - top) / vh * 100;      // how far into the stage, in percent of a screen height
    var a = SEG.hold, b = a + SEG.pull, c = b + SEG.rest, d = c + SEG.push;
    var s;
    if (x <= a) s = 1;
    else if (x <= b) s = 1 + (fit - 1) * ease((x - a) / SEG.pull);
    else if (x <= c) s = fit;
    else if (x <= d) s = fit + (1 - fit) * ease((x - c) / SEG.push);
    else s = 1;
    var roomO = clamp((1 - s) / (1 - fit), 0, 1);
    monitor.style.setProperty("--s", s.toFixed(4));
    monitor.style.setProperty("--ty", (-5 * roomO).toFixed(2) + "vh");
    stage.style.setProperty("--room-o", roomO.toFixed(3));
    if (roomGL) roomGL.update(roomO);
    stage.style.setProperty("--room-s", (1.18 - 0.18 * roomO).toFixed(4));
    monitor.style.setProperty("--screen-r", (3 * roomO).toFixed(2) + "vmin");
    monitor.style.setProperty("--crt", (0.03 + 0.72 * roomO).toFixed(2));
    monitor.style.setProperty("--glare", roomO.toFixed(2));
    if (state.lastRoom !== undefined && state.lastRoom < 0.5 && roomO >= 0.5) Sfx.whoosh();
    state.lastRoom = roomO;
    setScene(x < c + SEG.push * 0.55 ? "hero" : "work");
    if (glass) glass.scroll(clamp(x / (SEG.hold + SEG.pull), 0, 1));
    if (state.scene === "work" && !state.playing && N) {
      var idx = x > d ? clamp(Math.floor((x - d) / browse * N), 0, N - 1) : 0;
      if (idx !== state.idx) setActive(idx);
    }
  }
  function onScroll() { if (!ticking) { ticking = true; requestAnimationFrame(frame); } }

  function scrollToIndex(i) {
    var d = SEG.hold + SEG.pull + SEG.rest + SEG.push;
    var y = top + (d + ((i + 0.5) / N) * browse) * vh / 100;
    scrollTo({ top: y, behavior: reduce ? "auto" : "smooth" });
  }

  /* ---------------------------------------------------------------------------------------------------------------
     the playables on phone screens */
  function mountFor(i) {
    unmountAll();
    var p = phones[i]; if (!p || state.scene !== "work") return;
    var f = document.createElement("iframe");
    f.src = p.dataset.src; f.title = p.dataset.title + " — playable"; f.setAttribute("sandbox", SANDBOX);
    f.setAttribute("allow", "autoplay; fullscreen; accelerometer; gyroscope");
    p.insertBefore(f, $(".phone__veil", p));
  }
  function unmountAll() { phones.forEach(function (p) { var f = $("iframe", p); if (f) f.remove(); p.classList.remove("is-playing"); }); }

  function setActive(i, force) {
    if (!N) return;
    if (i === state.idx && !force) return;
    state.idx = i;
    phones.forEach(function (p, j) {
      var d = j - i, ad = Math.abs(d);
      p.style.setProperty("--d", d); p.style.setProperty("--ad", ad);
      p.dataset.far = ad > 2 ? "1" : "0";
      p.setAttribute("aria-hidden", d === 0 ? "false" : "true");
    });
    listBtns.forEach(function (b, j) { b.classList.toggle("is-active", j === i); });
    var btn = listBtns[i], list = $("#wList");
    if (btn && list) list.scrollTop = btn.offsetTop - list.clientHeight / 2 + btn.offsetHeight / 2;
    var p = phones[i];
    $("#wTitle").textContent = p.dataset.title;
    $("#wMeta").textContent = "HTML5 playable · " + p.dataset.by;
    $("#wNum").textContent = (i < 9 ? "0" : "") + (i + 1);
    mountFor(i);
    if (!force) Sfx.tick();
  }

  function play(i) {
    if (i !== state.idx) return;
    var p = phones[i]; if (!p) return;
    if (!$("iframe", p)) mountFor(i);
    p.classList.add("is-playing"); state.playing = true;
    var f = $("iframe", p); if (f) f.focus();
  }
  function stopPlaying() { state.playing = false; phones.forEach(function (p) { p.classList.remove("is-playing"); }); }

  function openModal() {
    var p = phones[state.idx]; if (!p) return;
    unmountAll(); state.playing = false; state.modal = true;
    var m = $("#modal"), stageEl = $(".modal__stage", m), f = document.createElement("iframe");
    f.src = p.dataset.src; f.title = p.dataset.title; f.setAttribute("sandbox", SANDBOX); f.setAttribute("allow", "autoplay; fullscreen; accelerometer; gyroscope");
    stageEl.innerHTML = ""; stageEl.appendChild(f); $("#modalTitle").textContent = p.dataset.title;
    m.classList.add("is-open"); document.documentElement.style.overflow = "hidden";
  }
  function closeModal() {
    var m = $("#modal"); if (!m.classList.contains("is-open")) return;
    m.classList.remove("is-open"); $(".modal__stage", m).innerHTML = ""; document.documentElement.style.overflow = ""; state.modal = false; mountFor(state.idx);
  }

  if (N) {
    listBtns.forEach(function (b) { b.addEventListener("click", function () { stopPlaying(); scrollToIndex(+b.dataset.i); }); });
    phones.forEach(function (p) {
      p.addEventListener("click", function (e) {
        var i = +p.dataset.i;
        if (e.target.closest(".phone__stop")) { stopPlaying(); return; }
        if (i !== state.idx) { stopPlaying(); scrollToIndex(i); return; }
        if (!state.playing) play(i);
      });
    });
    $("#wPlay").addEventListener("click", function () { play(state.idx); });
    $("#wFull").addEventListener("click", openModal);
    $("#modalClose").addEventListener("click", closeModal);
    var sx = null;   // swipe on the phones
    var ph = $("#phones");
    ph.addEventListener("pointerdown", function (e) { sx = state.playing ? null : e.clientX; });
    ph.addEventListener("pointerup", function (e) { if (sx === null) return; var dx = e.clientX - sx; sx = null; if (Math.abs(dx) > 50) scrollToIndex(clamp(state.idx + (dx < 0 ? 1 : -1), 0, N - 1)); });
    addEventListener("keydown", function (e) {
      if (e.key === "Escape") { stopPlaying(); closeModal(); return; }
      if (state.scene === "work" && !state.playing && !state.modal && /^(ArrowLeft|ArrowRight)$/.test(e.key) && stageInView()) {
        e.preventDefault(); scrollToIndex(clamp(state.idx + (e.key === "ArrowRight" ? 1 : -1), 0, N - 1));
      }
    });
  }
  function stageInView() { var r = stage.getBoundingClientRect(); return r.top <= 0 && r.bottom > vh * 0.6; }

  /* ---------------------------------------------------------------------------------------------------------------
     the glass monogram (three.js): a transparent, glossy "HJ" that follows the pointer */
  function studioEnv(T, renderer) {
    // a little studio to reflect: bright panels in the accent colours
    var env = new T.Scene(); env.background = new T.Color(0x070605);
    [[0xffffff, 8, 16, 3, 0, 8, 2], [0xd9b48a, 7, 3, 14, -9, 0, 3], [0xf0d3a8, 6, 3, 12, 9, 1, 4], [0xffe0b0, 4, 12, 2, 0, -8, 3], [0xffffff, 4, 2, 10, 0, 1, -9]].forEach(function (p) {
      var m = new T.Mesh(new T.PlaneGeometry(p[3], p[4]), new T.MeshBasicMaterial({ color: new T.Color(p[0]).multiplyScalar(p[1]), side: T.DoubleSide }));
      m.position.set(p[5], p[6], p[7]); m.lookAt(0, 0, 0); env.add(m);
    });
    var pm = new T.PMREMGenerator(renderer), tex = pm.fromScene(env, 0.03).texture; pm.dispose();
    return tex;
  }

  var glass = null, roomGL = null;
  function initGlass() {
    var canvas = $("#glass"), fb = $("#heroFallback");
    var fail = function () { if (fb) fb.hidden = false; if (canvas) canvas.hidden = true; return null; };
    if (!canvas || !window.THREE || reduce) return fail();
    var T = window.THREE, renderer;
    try { renderer = new T.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, powerPreference: "high-performance" }); } catch (e) { return fail(); }
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.6));
    renderer.outputEncoding = T.sRGBEncoding; renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.0;
    var scene = new T.Scene(), camera = new T.PerspectiveCamera(30, 1, 0.1, 100);

    scene.environment = studioEnv(T, renderer);
    var key = new T.DirectionalLight(0xffffff, 2.4); key.position.set(4, 6, 8); scene.add(key);
    var rim = new T.PointLight(0xd9b48a, 140, 40); rim.position.set(-6, -3, 5); scene.add(rim);

    // the "H" and the "J", built from the same outlines as the logo
    var S = 80, K = Math.tan(13 * Math.PI / 180);
    var P = function (x, y) { return new T.Vector2((x - 215) / S, (185 - y) / S); };
    var H = new T.Shape(); [[40, 30], [94, 30], [94, 150], [154, 150], [154, 30], [208, 30], [208, 330], [154, 330], [154, 204], [94, 204], [94, 330], [40, 330]].forEach(function (q, i) { var v = P(q[0], q[1]); i ? H.lineTo(v.x, v.y) : H.moveTo(v.x, v.y); });
    var J = new T.Shape(), v;
    v = P(300, 30); J.moveTo(v.x, v.y); v = P(354, 30); J.lineTo(v.x, v.y); v = P(354, 250); J.lineTo(v.x, v.y);
    var bez = function (c1x, c1y, c2x, c2y, x, y) { var a = P(c1x, c1y), b = P(c2x, c2y), c = P(x, y); J.bezierCurveTo(a.x, a.y, b.x, b.y, c.x, c.y); };
    bez(354, 308, 322, 340, 268, 340); bez(246, 340, 230, 336, 218, 330); v = P(218, 278); J.lineTo(v.x, v.y);
    bez(228, 282, 240, 284, 252, 284); bez(286, 284, 300, 270, 300, 240); J.closePath();
    var opts = { depth: 0.6, bevelEnabled: true, bevelThickness: 0.1, bevelSize: 0.09, bevelSegments: 8, curveSegments: 32 };
    var shear = new T.Matrix4().set(1, K, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1);
    var mat = new T.MeshPhysicalMaterial({ color: 0xf0dcc0, metalness: 0, roughness: 0.03, transmission: 1, thickness: 0.6, ior: 1.15, clearcoat: 1, clearcoatRoughness: 0.03,
      envMapIntensity: 1.5, attenuationColor: new T.Color(0xe9bf86), attenuationDistance: 3, iridescence: 0.3, iridescenceIOR: 1.3, specularIntensity: 1 });
    var group = new T.Group();
    [H, J].forEach(function (sh) { var g = new T.ExtrudeGeometry(sh, opts); g.applyMatrix4(shear); g.translate(0, 0, -0.3); group.add(new T.Mesh(g, mat)); });
    scene.add(group);

    // the name, drawn into the scene so the glass bends it (the page keeps its own copy for search engines and screen readers)
    var nameMesh = new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshBasicMaterial({ transparent: false, alphaTest: 0.4, toneMapped: false }));
    nameMesh.material.alphaToCoverage = true; nameMesh.position.z = -1.7; scene.add(nameMesh);
    var nameTex = null, namePortrait = null;
    function drawName(portrait) {
      var cw = portrait ? 1500 : 3400, ch = portrait ? 1500 : 800, cv = document.createElement("canvas"); cv.width = cw; cv.height = ch;
      var g = cv.getContext("2d"), k = Math.tan(13 * Math.PI / 180), font = function (px) { return "900 " + px + 'px "Big Shoulders Display", Impact, "Arial Narrow", sans-serif'; };
      g.textAlign = "left"; g.textBaseline = "middle";
      function fit(text, width) { g.font = font(100); return 100 * width / g.measureText(text).width; }
      function skewAt(cy) { g.setTransform(1, 0, -k, 1, k * cy, 0); }
      var blue = g.createLinearGradient(0, 0, 0, ch); blue.addColorStop(0.15, "#f6e2c0"); blue.addColorStop(0.55, "#d9b48a"); blue.addColorStop(1, "#a8814f");
      if (portrait) {
        var s1 = fit("HIMANSHU", cw * 0.86), s2 = fit("JOSHI", cw * 0.86), sz = Math.min(s1, s2 * 1.0, 520);
        g.font = font(sz); skewAt(ch * 0.4); g.fillStyle = "#f3efe8"; g.shadowColor = "rgba(255,255,255,.2)"; g.shadowBlur = 20; g.fillText("HIMANSHU", (cw - g.measureText("HIMANSHU").width) / 2, ch * 0.4);
        skewAt(ch * 0.64); g.fillStyle = blue; g.shadowColor = "rgba(217, 180, 138,.7)"; g.shadowBlur = 16; g.fillText("JOSHI", (cw - g.measureText("JOSHI").width) / 2, ch * 0.64);
      } else {
        var gap = 0.2, sz2 = fit("HIMANSHU JOSHI", cw * 0.9) * 0.96; g.font = font(sz2);
        var wa = g.measureText("HIMANSHU").width, wb = g.measureText("JOSHI").width, total = wa + wb + sz2 * gap, x0 = (cw - total) / 2, cy = ch * 0.5;
        skewAt(cy); g.fillStyle = "#f3efe8"; g.shadowColor = "rgba(255,255,255,.18)"; g.shadowBlur = 24; g.fillText("HIMANSHU", x0, cy);
        g.fillStyle = blue; g.shadowColor = "rgba(217, 180, 138,.55)"; g.shadowBlur = 22; g.fillText("JOSHI", x0 + wa + sz2 * gap, cy);
      }
      if (nameTex) nameTex.dispose();
      nameTex = new T.CanvasTexture(cv); nameTex.encoding = T.sRGBEncoding; nameTex.anisotropy = renderer.capabilities.getMaxAnisotropy(); nameTex.generateMipmaps = true; nameTex.minFilter = T.LinearMipmapLinearFilter;
      nameMesh.material.map = nameTex; nameMesh.material.needsUpdate = true; nameMesh.userData.ratio = ch / cw; namePortrait = portrait;
    }

    var pointer = { x: 0, y: 0 }, rot = { x: 0, y: 0 }, running = false, scrollP = 0, started = performance.now(), gY = 0, gS = 1;
    addEventListener("pointermove", function (e) { pointer.x = (e.clientX / innerWidth - 0.5) * 2; pointer.y = (e.clientY / innerHeight - 0.5) * 2; }, { passive: true });
    function resize() {
      var w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return;
      renderer.setSize(w, h, false); camera.aspect = w / h;
      var d = Math.max(12.4, 7.4 / (0.536 * camera.aspect)); camera.position.set(0, 0.05, d); camera.updateProjectionMatrix();
      var portrait = w / h < 0.85; if (portrait !== namePortrait) drawName(portrait);
      var visH = 2 * (d + 1.7) * Math.tan(camera.fov * Math.PI / 360), visW = visH * camera.aspect;
      var pw = portrait ? visW * 0.98 : visW * 0.97; nameMesh.scale.set(pw, pw * nameMesh.userData.ratio, 1);
      nameMesh.position.y = portrait ? -visH * 0.07 : -visH * 0.025;
      gY = portrait ? visH * 0.15 : visH * 0.085; gS = portrait ? 0.8 : 0.94;
    }
    var ready = function () { resize(); heroScene.classList.add("hero--gl"); };
    new ResizeObserver(resize).observe(canvas);
    (document.fonts && document.fonts.load ? document.fonts.load('900 100px "Big Shoulders Display"') : Promise.resolve()).then(function () { namePortrait = null; ready(); }, ready);
    resize();
    function loop(now) {
      if (!running) return;
      var t = (now - started) * 0.001;
      rot.x += (pointer.y * 0.28 - rot.x) * 0.06; rot.y += (pointer.x * 0.55 - rot.y) * 0.06;
      group.rotation.x = rot.x + Math.sin(t * 0.7) * 0.05;
      group.rotation.y = 0.38 + rot.y + Math.sin(t * 0.45) * 0.22 + scrollP * 1.6;
      group.position.y = gY + Math.sin(t * 0.9) * 0.1;
      group.scale.setScalar(gS * (1 + scrollP * 0.1));
      renderer.render(scene, camera);
      requestAnimationFrame(loop);
    }
    return {
      start: function () { if (!running) { running = true; resize(); requestAnimationFrame(loop); } },
      stop: function () { running = false; },
      scroll: function (p) { scrollP = p; }
    };
  }

  /* ---------------------------------------------------------------------------------------------------------------
     the room: free CC0 models from Poly Haven standing around the monitor */
  function initRoom() {
    var canvas = $("#roomGL"); if (!canvas || !window.THREE || !window.GLTFLoader || reduce) return null;
    $(".stage__pin").appendChild(canvas);   // lives above the monitor so props can stand in front of it
    var T = window.THREE, renderer;
    try { renderer = new T.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, powerPreference: "high-performance" }); } catch (e) { return null; }
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));
    renderer.outputEncoding = T.sRGBEncoding; renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = 0.85;
    var scene = new T.Scene(), camera = new T.PerspectiveCamera(22, 1, 0.1, 400), DIST = 60;
    scene.environment = studioEnv(T, renderer);
    var key = new T.DirectionalLight(0xffe6c4, 1.5); key.position.set(-5, 9, 8); scene.add(key);
    var rim = new T.PointLight(0xd9b48a, 90, 120); rim.position.set(10, 4, 10); scene.add(rim);
    var base = canvas.dataset.models || "/static/models/";
    // x / y: where the base of the model stands (fraction of the screen); h: its height (fraction of screen height)
    var DEFS = [
      { id: "potted_plant_02", x: 0.065, y: 0.94, h: 0.46, ry: 0.5, p: { x: 0.1, y: 0.985, h: 0.22 } },
      { id: "potted_plant_04", x: 0.94, y: 0.93, h: 0.2, ry: -0.7, p: { x: 0.92, y: 0.985, h: 0.1 } },
      { id: "boombox", x: 0.3, y: 0.965, h: 0.15, ry: 0.4, p: { x: 0.36, y: 0.985, h: 0.06 } },
      { id: "gaming_console", x: 0.79, y: 0.835, w: 0.2, ry: -0.5, p: { x: 0.74, y: 0.985, w: 0.15 } },
      { id: "gamepad", x: 0.6, y: 0.925, w: 0.13, ry: 0.35, rx: 0.5, p: { x: 0.57, y: 0.99, w: 0.07 } }
    ];
    var items = [], loaded = 0, w = 0, h = 0, wpp = 1, pointer = 0, vis = false, running = false, started = performance.now();
    var shadowTex = (function () { var c = document.createElement("canvas"); c.width = c.height = 128; var g = c.getContext("2d"), r = g.createRadialGradient(64, 64, 4, 64, 64, 64);
      r.addColorStop(0, "rgba(0,0,0,.65)"); r.addColorStop(1, "rgba(0,0,0,0)"); g.fillStyle = r; g.fillRect(0, 0, 128, 128); return new T.CanvasTexture(c); })();
    var loader = new window.GLTFLoader();
    function place() {
      items.forEach(function (it) {
        var d = (w / h < 0.8 && it.def.p) ? it.def.p : it.def;   // a smaller, tidier layout on tall phone screens
        var s = (d.w ? d.w * h * wpp / it.span : d.h * h * wpp / it.height);
        it.wrap.scale.setScalar(s);
        it.wrap.position.set((d.x - 0.5) * w * wpp, (0.5 - d.y) * h * wpp, 0);
      });
    }
    function resize() {
      w = canvas.clientWidth; h = canvas.clientHeight; if (!w || !h) return;
      renderer.setSize(w, h, false); camera.aspect = w / h; camera.position.set(0, 0, DIST); camera.updateProjectionMatrix();
      wpp = 2 * DIST * Math.tan(camera.fov * Math.PI / 360) / h; place();
    }
    function add(def) {
      loader.load(base + def.id + "/" + def.id + "_1k.gltf", function (gltf) {
        var obj = gltf.scene, box = new T.Box3().setFromObject(obj), size = box.getSize(new T.Vector3()), c = box.getCenter(new T.Vector3());
        obj.traverse(function (n) { if (n.isMesh && n.material) { (Array.isArray(n.material) ? n.material : [n.material]).forEach(function (m) { m.envMapIntensity = 0.35; }); } });
        obj.position.set(-c.x, -box.min.y, -c.z);
        var wrap = new T.Group(); wrap.add(obj);
        var sh = new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, toneMapped: false }));
        var sd = Math.max(size.x, size.z) * 1.9; sh.scale.set(sd, sd, 1); sh.rotation.x = -Math.PI / 2; sh.position.y = 0.002 * size.y; wrap.add(sh);
        scene.add(wrap);
        items.push({ def: def, wrap: wrap, height: size.y, span: Math.max(size.x, size.z) });
        if (++loaded === DEFS.length) { room.classList.add("room--gl"); }
        resize();
      }, undefined, function () { /* a missing model just leaves the CSS props in place */ });
    }
    function loop(now) {
      if (!vis) { running = false; return; }
      var t = (now - started) * 0.001;
      items.forEach(function (it, i) {
        it.wrap.rotation.y = it.def.ry + Math.sin(t * 0.5 + i * 1.7) * 0.14 + pointer * 0.3;
        it.wrap.rotation.x = (it.def.rx || 0.1);
      });
      renderer.render(scene, camera);
      requestAnimationFrame(loop);
    }
    addEventListener("pointermove", function (e) { pointer = (e.clientX / innerWidth - 0.5) * 2; }, { passive: true });
    new ResizeObserver(resize).observe(canvas);
    var go = function () { DEFS.forEach(add); resize(); };
    if ("requestIdleCallback" in window) requestIdleCallback(go, { timeout: 2500 }); else setTimeout(go, 1200);
    return {
      update: function (o) { vis = o > 0.02; if (vis && !running && items.length) { running = true; requestAnimationFrame(loop); } }
    };
  }

  /* ---------------------------------------------------------------------------------------------------------------
     mini projects: a 3D coverflow */
  (function () {
    var flow = $("#flow"); if (!flow) return;
    var all = $$(".flow__card", flow), list = all.slice(), cur = Math.floor((all.length - 1) / 2), dragged = false;
    var small = $("#fSmall"), title = $("#fTitle");
    function layout() {
      list.forEach(function (c, i) {
        var d = i - cur, ad = Math.abs(d);
        c.style.setProperty("--d", d); c.style.setProperty("--ad", ad); c.dataset.far = ad > 3 ? "1" : "0";
        c.classList.toggle("is-active", d === 0); c.tabIndex = d === 0 ? 0 : -1;
      });
      var a = list[cur];
      if (a) { small.textContent = a.dataset.cat + (a.dataset.tools ? " · " + a.dataset.tools : ""); title.textContent = a.dataset.title; }
    }
    function go(i, quiet) { var n = clamp(i, 0, list.length - 1); if (n === cur) return; cur = n; layout(); if (!quiet) Sfx.tick(); }
    $("#fPrev").addEventListener("click", function () { go(cur - 1); });
    $("#fNext").addEventListener("click", function () { go(cur + 1); });
    $$("#flowFilters .chip").forEach(function (chip) {
      chip.addEventListener("click", function () {
        $$("#flowFilters .chip").forEach(function (c) { c.classList.remove("on"); }); chip.classList.add("on");
        var f = chip.dataset.f;
        list = all.filter(function (c) { return f === "all" || c.dataset.cat === f; });
        all.forEach(function (c) { c.hidden = list.indexOf(c) < 0; });
        cur = Math.floor((list.length - 1) / 2); layout();
      });
    });
    var sx = 0, startCur = 0, down = false;
    flow.addEventListener("pointerdown", function (e) { if (e.button) return; down = true; dragged = false; sx = e.clientX; startCur = cur; });
    addEventListener("pointermove", function (e) {
      if (!down) return;
      var dx = e.clientX - sx; if (Math.abs(dx) > 8) { dragged = true; flow.classList.add("is-drag"); }
      if (dragged) go(startCur - Math.round(dx / ((all[0] ? all[0].offsetWidth : 200) * 0.5)), true);
    });
    addEventListener("pointerup", function () { down = false; flow.classList.remove("is-drag"); if (dragged) Sfx.tick(); setTimeout(function () { dragged = false; }, 60); });
    flow.addEventListener("click", function (e) {
      var card = e.target.closest(".flow__card"); if (!card) return;
      if (dragged) { e.preventDefault(); return; }
      var i = list.indexOf(card);
      if (i !== cur) { e.preventDefault(); go(i); }
    });
    addEventListener("keydown", function (e) {
      if (!/^(ArrowLeft|ArrowRight)$/.test(e.key) || state.scene === "work" && stageInView()) return;
      var r = flow.getBoundingClientRect();
      if (r.top < innerHeight * 0.7 && r.bottom > innerHeight * 0.3) { e.preventDefault(); go(cur + (e.key === "ArrowRight" ? 1 : -1)); }
    });
    layout();
  })();

  /* ---------------------------------------------------------------------------------------------------------------
     the book */
  (function () {
    var book = $("#book"); if (!book) return;
    var leaves = $$(".leaf", book), L = leaves.length, cur = 0, num = $("#bNum"), prev = $("#bPrev"), next = $("#bNext");
    function render() {
      leaves.forEach(function (l, i) { l.classList.toggle("is-flipped", i < cur); l.style.zIndex = i < cur ? i + 1 : L - i; });
      num.textContent = (cur + 1) + " / " + (L + 1); prev.disabled = cur === 0; next.disabled = cur === L;
    }
    function go(n) { n = clamp(n, 0, L); if (n === cur) return; cur = n; render(); Sfx.flip(); }
    prev.addEventListener("click", function () { go(cur - 1); });
    next.addEventListener("click", function () { go(cur + 1); });
    book.addEventListener("click", function (e) {
      if (e.target.closest("a")) return;
      var r = book.getBoundingClientRect(); go(e.clientX > r.left + r.width / 2 ? cur + 1 : cur - 1);
    });
    addEventListener("keydown", function (e) {
      if (!/^(ArrowLeft|ArrowRight)$/.test(e.key)) return;
      var r = book.getBoundingClientRect();
      if (r.top < innerHeight * 0.6 && r.bottom > innerHeight * 0.4) { e.preventDefault(); go(cur + (e.key === "ArrowRight" ? 1 : -1)); }
    });
    render();
  })();

  /* ---------------------------------------------------------------------------------------------------------------
     start */
  measure();
  addEventListener("resize", function () { measure(); frame(); });
  addEventListener("scroll", onScroll, { passive: true });
  addEventListener("load", function () { measure(); frame(); });
  function boot3d() {
    if (boot3d.done) return; boot3d.done = true;
    glass = initGlass(); roomGL = initRoom();
    if (glass && state.scene === "hero") glass.start();
    frame();
  }
  if (window.THREE && window.GLTFLoader) boot3d();
  else { addEventListener("hj:three", boot3d, { once: true }); setTimeout(boot3d, 7000); }
  frame();
})();
