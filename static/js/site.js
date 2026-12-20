/* Himanshu Joshi: portfolio v3, shared behaviour (every page):
   sound effects + toggle, the intro, the menu, the video-editor timecode, reveal on scroll, copy buttons, and the Playables page. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- sound: tiny synthesised effects, no files; off with one click ---------- */
  var Sfx = (function () {
    var ctx = null, master = null, on = true;
    try { on = localStorage.getItem("hjSound") !== "0"; } catch (e) {}
    function ensure() {
      if (ctx) return ctx;
      var AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      ctx = new AC(); master = ctx.createGain(); master.gain.value = 0.55; master.connect(ctx.destination);
      return ctx;
    }
    function unlock() { var c = ensure(); if (c && c.state === "suspended") c.resume(); }
    function tone(freq, dur, type, vol, to) {
      if (!on) return; var c = ensure(); if (!c || c.state !== "running") return;
      var t = c.currentTime, o = c.createOscillator(), g = c.createGain();
      o.type = type || "sine"; o.frequency.setValueAtTime(freq, t);
      if (to) o.frequency.exponentialRampToValueAtTime(to, t + dur);
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(vol || 0.05, t + 0.012); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.connect(g); g.connect(master); o.start(t); o.stop(t + dur + 0.03);
    }
    function noise(dur, vol, freq) {
      if (!on) return; var c = ensure(); if (!c || c.state !== "running") return;
      var n = Math.floor(c.sampleRate * dur), buf = c.createBuffer(1, n, c.sampleRate), d = buf.getChannelData(0), i;
      for (i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n);
      var src = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain();
      src.buffer = buf; f.type = "bandpass"; f.frequency.value = freq || 1400; f.Q.value = 0.7; g.gain.value = vol || 0.05;
      src.connect(f); f.connect(g); g.connect(master); src.start();
    }
    return {
      isOn: function () { return on; },
      set: function (v) { on = !!v; try { localStorage.setItem("hjSound", on ? "1" : "0"); } catch (e) {} },
      unlock: unlock,
      tick: function () { tone(2100, 0.025, "square", 0.01); },
      blip: function () { tone(620, 0.1, "triangle", 0.05, 980); },
      power: function () { tone(70, 1.1, "sawtooth", 0.045, 360); setTimeout(function () { tone(540, 0.18, "triangle", 0.05, 1080); }, 700); },
      whoosh: function () { noise(0.55, 0.06, 900); },
      flip: function () { noise(0.2, 0.05, 2400); },
      glitch: function () { noise(0.14, 0.05, 3200); tone(180, 0.12, "square", 0.02, 90); }
    };
  })();
  var HJ = window.HJ = window.HJ || {};
  HJ.Sfx = Sfx;
  ["pointerdown", "keydown", "touchstart"].forEach(function (ev) { addEventListener(ev, function once() { Sfx.unlock(); removeEventListener(ev, once, true); }, true); });

  var soundBtn = $(".sound");
  function paintSound() {
    if (!soundBtn) return;
    soundBtn.setAttribute("aria-pressed", Sfx.isOn() ? "true" : "false");
    soundBtn.querySelector("b").textContent = Sfx.isOn() ? "on" : "off";
  }
  if (soundBtn) {
    paintSound();
    soundBtn.addEventListener("click", function () { Sfx.set(!Sfx.isOn()); paintSound(); Sfx.unlock(); Sfx.blip(); });
  }
  document.addEventListener("mouseover", function (e) { if (e.target.closest && e.target.closest(".nav__links a, .chip, .btn, .round, .work__list button")) Sfx.tick(); });
  document.addEventListener("click", function (e) { if (e.target.closest && e.target.closest(".btn, .chip, .round")) Sfx.blip(); });

  /* ---------- the intro (home page, once per visit) ---------- */
  var intro = $("#intro");
  if (intro && !document.documentElement.classList.contains("no-intro")) {
    document.documentElement.style.overflow = "hidden";
    var entered = false;
    var enter = function () {
      if (entered) return; entered = true;
      try { sessionStorage.setItem("hjIntro", "1"); } catch (e) {}
      Sfx.unlock(); Sfx.power();
      intro.classList.add("is-gone");
      document.documentElement.style.overflow = "";
      document.dispatchEvent(new Event("hj:enter"));
    };
    intro.addEventListener("click", enter);
    $("#introSkip").addEventListener("click", function (e) { e.stopPropagation(); enter(); });
    addEventListener("keydown", function (e) { if (!entered && (e.key === "Enter" || e.key === " " || e.key === "Escape")) { e.preventDefault(); enter(); } });
    if (reduce) enter();
  }

  /* ---------- menu ---------- */
  var toggle = $(".nav__toggle"), menu = $("#menu");
  if (toggle && menu) {
    var setMenu = function (open) {
      menu.classList.toggle("is-open", open); toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.textContent = open ? "Close" : "Menu"; document.documentElement.style.overflow = open ? "hidden" : "";
    };
    toggle.addEventListener("click", function () { setMenu(!menu.classList.contains("is-open")); });
    $$("a", menu).forEach(function (a) { a.addEventListener("click", function () { setMenu(false); }); });
    addEventListener("keydown", function (e) { if (e.key === "Escape" && menu.classList.contains("is-open")) setMenu(false); });
  }

  /* ---------- timecode, like a video editor: it runs as you scroll ---------- */
  var tc = $("#tc");
  if (tc) {
    var pad = function (n) { return (n < 10 ? "0" : "") + n; };
    var paint = function () {
      var s = Math.max(0, scrollY) / 38, f = Math.floor((s % 1) * 24);
      tc.textContent = pad(Math.floor(s / 3600)) + ":" + pad(Math.floor(s % 3600 / 60)) + ":" + pad(Math.floor(s % 60)) + ":" + pad(f);
    }, busy = false;
    addEventListener("scroll", function () { if (!busy) { busy = true; requestAnimationFrame(function () { busy = false; paint(); }); } }, { passive: true });
    paint();
  }

  /* ---------- reveal on scroll ---------- */
  var rv = $$(".rv");
  if (rv.length) {
    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); } }); }, { threshold: 0.12 });
      rv.forEach(function (el) { io.observe(el); });
    } else { rv.forEach(function (el) { el.classList.add("is-in"); }); }
  }

  /* ---------- copy buttons ---------- */
  $$("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var done = function () { var t = b.textContent; b.textContent = "Copied"; setTimeout(function () { b.textContent = t; }, 1400); };
      if (navigator.clipboard) navigator.clipboard.writeText(b.getAttribute("data-copy")).then(done, done); else done();
    });
  });

  /* ---------- Playables page: lazy live previews + fullscreen ---------- */
  var SANDBOX = "allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals allow-pointer-lock allow-forms";
  HJ.SANDBOX = SANDBOX;
  var frames = $$(".play__frame");
  if (frames.length) {
    var mount = function (box) {
      if (box.dataset.mounted) return; box.dataset.mounted = "1";
      var f = document.createElement("iframe");
      f.src = box.dataset.src; f.title = box.dataset.title + " — live preview"; f.loading = "lazy";
      f.setAttribute("allow", "autoplay; fullscreen; accelerometer; gyroscope"); f.setAttribute("sandbox", SANDBOX);
      f.addEventListener("load", function () { var s = box.querySelector(".play__spin"); if (s) s.remove(); });
      box.insertBefore(f, box.firstChild);
    };
    if ("IntersectionObserver" in window) {
      var po = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { mount(e.target); po.unobserve(e.target); } }); }, { rootMargin: "240px" });
      frames.forEach(function (b) { po.observe(b); });
    } else { frames.forEach(mount); }
    var releaseAll = function (except) { frames.forEach(function (b) { if (b !== except) b.classList.remove("is-live"); }); };
    document.addEventListener("pointerdown", function (e) { releaseAll(e.target.closest(".play__frame")); });
    frames.forEach(function (box) {
      box.querySelector(".play__veil").addEventListener("click", function () { mount(box); box.classList.add("is-live"); var f = box.querySelector("iframe"); if (f) f.focus(); });
      box.querySelector(".play__exit").addEventListener("click", function () { box.classList.remove("is-live"); });
      box.addEventListener("mouseleave", function () { box.classList.remove("is-live"); });
    });
    var modal = $(".modal"), stage = modal && $(".modal__stage", modal), mTitle = modal && $("[data-modal-title]", modal);
    if (modal) {
      var closeModal = function () { modal.classList.remove("is-open"); stage.innerHTML = ""; document.documentElement.style.overflow = ""; };
      $$("[data-fullscreen]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var box = btn.closest(".play").querySelector(".play__frame"), f = document.createElement("iframe");
          f.src = box.dataset.src; f.title = box.dataset.title; f.setAttribute("allow", "autoplay; fullscreen; accelerometer; gyroscope"); f.setAttribute("sandbox", SANDBOX);
          stage.innerHTML = ""; stage.appendChild(f); mTitle.textContent = box.dataset.title;
          modal.classList.add("is-open"); document.documentElement.style.overflow = "hidden";
        });
      });
      $("[data-close]", modal).addEventListener("click", closeModal);
      addEventListener("keydown", function (e) { if (e.key === "Escape") closeModal(); });
    }
  }
})();
