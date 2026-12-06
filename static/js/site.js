/* Himanshu Joshi — portfolio v2 behaviour */
(function () {
  "use strict";

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var root = document.documentElement;

  /* ---------- starfield ---------- */
  var starCanvas = document.getElementById("stars");
  if (starCanvas) {
    var sctx = starCanvas.getContext("2d");
    var stars = [];
    var resizeStars = function () {
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      starCanvas.width = innerWidth * dpr;
      starCanvas.height = innerHeight * dpr;
      sctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      stars = [];
      var n = Math.round((innerWidth * innerHeight) / 5500);
      for (var i = 0; i < n; i++) {
        stars.push({ x: Math.random() * innerWidth, y: Math.random() * innerHeight, r: Math.random() * 1.2 + 0.2, p: Math.random() * 6.28, s: Math.random() * 0.02 + 0.004 });
      }
    };
    var drawStars = function () {
      sctx.clearRect(0, 0, innerWidth, innerHeight);
      for (var i = 0; i < stars.length; i++) {
        var s = stars[i];
        s.p += s.s;
        sctx.globalAlpha = 0.25 + 0.55 * Math.abs(Math.sin(s.p));
        sctx.fillStyle = i % 9 === 0 ? "#d9b48a" : "#ece9e3";
        sctx.beginPath();
        sctx.arc(s.x, s.y, s.r, 0, 6.283);
        sctx.fill();
      }
      if (!reduce) requestAnimationFrame(drawStars);
    };
    resizeStars();
    drawStars();
    addEventListener("resize", resizeStars);
  }

  /* ---------- nav toggle ---------- */
  var nav = document.querySelector(".nav");
  var toggle = document.querySelector(".nav__toggle");
  if (nav && toggle) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("is-open");
      toggle.textContent = open ? "Close" : "Menu";
      toggle.setAttribute("aria-expanded", open);
    });
    nav.querySelectorAll(".nav__links a").forEach(function (a) {
      a.addEventListener("click", function () { nav.classList.remove("is-open"); toggle.textContent = "Menu"; });
    });
  }

  if (nav) {
    var onScroll = function () { nav.classList.toggle("is-scrolled", scrollY > 40); };
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  /* ---------- loader ---------- */
  var loader = document.querySelector(".loader");
  var ready = function () {
    root.classList.add("is-ready");
    if (loader) loader.classList.add("is-done");
    document.dispatchEvent(new Event("site:ready"));
  };
  if (loader) {
    var enter = loader.querySelector("[data-enter]");
    var shown = false;
    try { shown = sessionStorage.getItem("hj-entered") === "1"; } catch (e) {}
    if (shown) {
      loader.style.display = "none";
      ready();
    } else {
      var label = loader.querySelector(".loader__label");
      setTimeout(function () {
        if (label) label.textContent = "Ready";
        if (enter) enter.hidden = false;
      }, reduce ? 0 : 1400);
      if (enter) enter.addEventListener("click", function () {
        try { sessionStorage.setItem("hj-entered", "1"); } catch (e) {}
        ready();
      });
    }
  } else {
    ready();
  }

  /* ---------- reveal on scroll ---------- */
  var rvs = document.querySelectorAll(".rv");
  if ("IntersectionObserver" in window) {
    var rvObs = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("is-in"); rvObs.unobserve(e.target); }
      });
    }, { threshold: 0.12 });
    rvs.forEach(function (el, i) { el.style.transitionDelay = (i % 4) * 70 + "ms"; rvObs.observe(el); });
  } else {
    rvs.forEach(function (el) { el.classList.add("is-in"); });
  }

  /* ---------- hero cubes (three.js) ---------- */
  var cubeCanvas = document.getElementById("cubes");
  if (cubeCanvas && window.THREE) {
    var T = window.THREE;
    var renderer = new T.WebGLRenderer({ canvas: cubeCanvas, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
    var scene = new T.Scene();
    var camera = new T.PerspectiveCamera(38, 1, 0.1, 100);
    camera.position.set(0, 0, 15);

    scene.add(new T.AmbientLight(0xffffff, 0.35));
    var key = new T.PointLight(0xd9b48a, 2.4, 40);
    key.position.set(6, 5, 8);
    scene.add(key);
    var rim = new T.PointLight(0x7f8cff, 0.8, 40);
    rim.position.set(-8, -3, 4);
    scene.add(rim);

    /* speckled dark texture, painted once */
    var tc = document.createElement("canvas");
    tc.width = tc.height = 128;
    var tx = tc.getContext("2d");
    tx.fillStyle = "#121212";
    tx.fillRect(0, 0, 128, 128);
    for (var i = 0; i < 380; i++) {
      tx.fillStyle = "rgba(236,233,227," + (Math.random() * 0.55 + 0.1) + ")";
      tx.fillRect(Math.random() * 128, Math.random() * 128, Math.random() * 1.6 + 0.4, Math.random() * 1.6 + 0.4);
    }
    var tex = new T.CanvasTexture(tc);
    var geo = new T.BoxGeometry(1, 1, 1);
    var mat = new T.MeshStandardMaterial({ map: tex, roughness: 0.55, metalness: 0.35 });

    var COLS = 5, ROWS = 5, GAP = 1.38;
    var group = new T.Group();
    scene.add(group);
    var cubes = [];
    for (var r = 0; r < ROWS; r++) {
      for (var c = 0; c < COLS; c++) {
        if (r * COLS + c >= 23) continue; /* leave the grid a little broken */
        var m = new T.Mesh(geo, mat);
        var home = new T.Vector3((c - (COLS - 1) / 2) * GAP, ((ROWS - 1) / 2 - r) * GAP, 0);
        m.position.copy(home).add(new T.Vector3((Math.random() - 0.5) * 18, (Math.random() - 0.5) * 18, -10 - Math.random() * 12));
        m.userData = {
          home: home, vel: new T.Vector3(), spin: new T.Vector3(),
          rot0: new T.Vector3(Math.random() * 3, Math.random() * 3, Math.random() * 3),
          phase: Math.random() * 6.28, wait: Math.random() * 0.6
        };
        m.rotation.set(m.userData.rot0.x, m.userData.rot0.y, m.userData.rot0.z);
        group.add(m);
        cubes.push(m);
      }
    }

    var mode = "home"; /* home | blast */
    var mouse = { x: 0, y: 0 }, tilt = { x: 0, y: 0 };
    var drag = null, spin = { x: 0, y: 0 }; /* spin: extra rotation from dragging, eases back to rest */

    var size = function () {
      var w = cubeCanvas.clientWidth, h = cubeCanvas.clientHeight;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      /* visible world size at the cluster's depth */
      var visH = 2 * camera.position.z * Math.tan((camera.fov * Math.PI) / 360), visW = visH * camera.aspect;
      if (w > 860) {
        /* sit the cluster right of the headline on wide screens */
        group.position.set(3.4, 0.4, 0);
        group.scale.setScalar(1);
      } else {
        /* phones: fit the width and park the cluster in the band between the name and the headline */
        group.scale.setScalar(Math.min(0.85, (visW * 0.74) / (COLS * GAP)));
        group.position.set(0, visH * 0.11, 0);
      }
    };
    size();
    addEventListener("resize", size);

    var blast = function () {
      mode = "blast";
      cubes.forEach(function (m) {
        m.userData.vel.set((Math.random() - 0.5) * 0.5, (Math.random() - 0.3) * 0.5, (Math.random() - 0.2) * 0.4);
        m.userData.spin.set((Math.random() - 0.5) * 0.2, (Math.random() - 0.5) * 0.2, (Math.random() - 0.5) * 0.2);
      });
      setTimeout(function () { if (mode === "blast") mode = "home"; }, 1600);
    };
    /* tap or click scatters the cubes; dragging rotates the cluster; a drag that becomes a page scroll is simply dropped */
    var heroEl = document.querySelector(".hero");
    heroEl.addEventListener("pointerdown", function (e) {
      if (e.target.closest("a,button")) return;
      drag = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, moved: false };
    });
    addEventListener("pointermove", function (e) {
      if (e.pointerType === "mouse") {
        mouse.x = (e.clientX / innerWidth) * 2 - 1;
        mouse.y = (e.clientY / innerHeight) * 2 - 1;
      }
      if (!drag || e.pointerId !== drag.id) return;
      if (Math.abs(e.clientX - drag.sx) + Math.abs(e.clientY - drag.sy) > 8) drag.moved = true;
      /* keep the tilt modest so the grid is never seen edge-on and never looks squashed */
      spin.y = Math.max(-0.7, Math.min(0.7, spin.y + (e.clientX - drag.x) * 0.008));
      spin.x = Math.max(-0.45, Math.min(0.45, spin.x + (e.clientY - drag.y) * 0.008));
      drag.x = e.clientX; drag.y = e.clientY;
    });
    addEventListener("pointerup", function (e) {
      if (!drag || e.pointerId !== drag.id) return;
      var tapped = !drag.moved;
      drag = null;
      if (tapped && mode === "home") blast();
    });
    addEventListener("pointercancel", function () { drag = null; });

    var clock = new T.Clock();
    var assemble = false;
    document.addEventListener("site:ready", function () { assemble = true; });
    if (reduce) assemble = true;

    var tick = function () {
      var t = clock.getElapsedTime(), dt = Math.min(clock.getDelta(), 0.05) || 0.016;
      tilt.x += (mouse.y * 0.35 - tilt.x) * 0.04;
      tilt.y += (mouse.x * 0.5 - tilt.y) * 0.04;
      if (!drag) { spin.x *= 0.96; spin.y *= 0.96; }
      group.rotation.x = tilt.x + spin.x;
      group.rotation.y = tilt.y + spin.y;

      cubes.forEach(function (m) {
        var u = m.userData;
        if (!assemble) return;
        if (mode === "blast") {
          m.position.add(u.vel);
          u.vel.multiplyScalar(0.985);
          m.rotation.x += u.spin.x; m.rotation.y += u.spin.y; m.rotation.z += u.spin.z;
        } else {
          var target = u.home.clone();
          target.y += Math.sin(t * 0.9 + u.phase) * 0.12;
          target.z += Math.cos(t * 0.7 + u.phase) * 0.18;
          m.position.lerp(target, 0.045);
          m.rotation.x += (Math.sin(t * 0.4 + u.phase) * 0.35 - (m.rotation.x % 6.283)) * 0.02;
          m.rotation.y += (Math.cos(t * 0.35 + u.phase) * 0.35 - (m.rotation.y % 6.283)) * 0.02;
          m.rotation.z += (0 - (m.rotation.z % 6.283)) * 0.02;
        }
      });
      key.position.x = 6 + Math.sin(t * 0.6) * 2;
      renderer.render(scene, camera);
      requestAnimationFrame(tick);
    };
    tick();
  }

  /* ---------- playables: lazy live previews + fullscreen ---------- */
  var frames = document.querySelectorAll(".play__frame");
  if (frames.length) {
    var mount = function (box) {
      if (box.dataset.mounted) return;
      box.dataset.mounted = "1";
      var f = document.createElement("iframe");
      f.src = box.dataset.src;
      f.title = box.dataset.title + " — live preview";
      f.loading = "lazy";
      f.setAttribute("allow", "autoplay; fullscreen; accelerometer; gyroscope");
      f.setAttribute("sandbox", "allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals allow-pointer-lock allow-forms");
      f.addEventListener("load", function () {
        var s = box.querySelector(".play__spin");
        if (s) s.remove();
      });
      box.insertBefore(f, box.firstChild);
    };
    if ("IntersectionObserver" in window) {
      var pObs = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) { if (e.isIntersecting) { mount(e.target); pObs.unobserve(e.target); } });
      }, { rootMargin: "240px" });
      frames.forEach(function (b) { pObs.observe(b); });
    } else {
      frames.forEach(mount);
    }

    var releaseAll = function (except) {
      frames.forEach(function (b) { if (b !== except) b.classList.remove("is-live"); });
    };
    /* touch screens have no mouse-leave: tapping anywhere outside a live card hands scrolling back to the page */
    document.addEventListener("pointerdown", function (e) { releaseAll(e.target.closest(".play__frame")); });
    frames.forEach(function (box) {
      var veil = box.querySelector(".play__veil");
      box.querySelector(".play__exit").addEventListener("click", function () { box.classList.remove("is-live"); });
      veil.addEventListener("click", function () {
        mount(box);
        box.classList.add("is-live");
        var f = box.querySelector("iframe");
        if (f) f.focus();
      });
      /* once the pointer leaves, hand scrolling back to the page */
      box.addEventListener("mouseleave", function () { box.classList.remove("is-live"); });
    });

    var modal = document.querySelector(".modal");
    var stage = modal.querySelector(".modal__stage");
    var mTitle = modal.querySelector("[data-modal-title]");
    var closeModal = function () {
      modal.classList.remove("is-open");
      stage.innerHTML = "";
      document.body.style.overflow = "";
    };
    document.querySelectorAll("[data-fullscreen]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var box = btn.closest(".play").querySelector(".play__frame");
        var f = document.createElement("iframe");
        f.src = box.dataset.src;
        f.title = box.dataset.title;
        f.setAttribute("allow", "autoplay; fullscreen; accelerometer; gyroscope");
        f.setAttribute("sandbox", "allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals allow-pointer-lock allow-forms");
        stage.innerHTML = "";
        stage.appendChild(f);
        mTitle.textContent = box.dataset.title;
        modal.classList.add("is-open");
        document.body.style.overflow = "hidden";
      });
    });
    modal.querySelector("[data-close]").addEventListener("click", closeModal);
    addEventListener("keydown", function (e) { if (e.key === "Escape") closeModal(); });
  }
})();
