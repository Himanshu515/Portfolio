/* Admin portal: show times in your own time zone, select-all in the inbox, jump to the end of a thread. */
(function () {
  "use strict";
  document.querySelectorAll("time[data-ts]").forEach(function (t) {
    var raw = t.getAttribute("data-ts");
    if (!raw) return;
    var d = new Date(raw);
    if (isNaN(d.getTime())) return;
    t.textContent = d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
    t.title = raw;
  });

  var all = document.getElementById("all");
  if (all) {
    all.addEventListener("change", function () {
      document.querySelectorAll('input[name="ids"]').forEach(function (box) { box.checked = all.checked; });
    });
  }

  /* Bring in replies from Gmail: once on load, every minute while the page is visible, and whenever you press "Check mail". */
  var body = document.body, syncUrl = body.getAttribute("data-sync"), meta = document.querySelector('meta[name="csrf"]');
  if (syncUrl && meta) {
    var token = meta.getAttribute("content"), unreadAtLoad = parseInt(body.getAttribute("data-unread") || "0", 10), busy = false;
    var states = document.querySelectorAll(".syncstate"), fresh = document.getElementById("fresh"), freshText = document.getElementById("freshtext");
    var say = function (text, bad) { states.forEach(function (el) { el.textContent = text; el.className = "syncstate" + (bad ? " bad" : ""); }); };
    var check = function (force) {
      if (busy) return;
      busy = true;
      if (force) say("Checking Gmail…");
      var data = "csrf=" + encodeURIComponent(token) + (force ? "&force=1" : "");
      fetch(syncUrl, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: data })
        .then(function (r) { if (!r.ok) throw new Error("status " + r.status); return r.json(); })
        .then(function (d) {
          if (!d.ok && d.error) say("Mail check failed", true);
          else if (!d.skipped || force) say("Mail checked " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));   /* a skipped automatic check leaves the last message as it was */
          if (d.unread > unreadAtLoad || d.imported > 0) {
            var more = Math.max(d.imported, d.unread - unreadAtLoad);
            freshText.textContent = more + " new message" + (more === 1 ? "" : "s") + " arrived.";
            fresh.hidden = false;
          }
          if (d.unread < unreadAtLoad) unreadAtLoad = d.unread;
        })
        .catch(function () { say("Could not check mail", true); })
        .then(function () { busy = false; });
    };
    setTimeout(function () { check(false); }, 800);
    setInterval(function () { if (!document.hidden) check(false); }, 60000);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) check(false); });
    document.querySelectorAll('[data-action="checkmail"]').forEach(function (b) {
      b.addEventListener("click", function () { document.querySelectorAll("details.menu[open]").forEach(function (m) { m.removeAttribute("open"); }); check(true); });
    });
    var go = document.getElementById("freshgo");
    if (go) go.addEventListener("click", function (e) { e.preventDefault(); location.reload(); });
  }

  /* menus close when you tap anywhere else */
  document.addEventListener("click", function (e) {
    document.querySelectorAll("details.menu[open]").forEach(function (m) { if (!m.contains(e.target)) m.removeAttribute("open"); });
  });

  /* phone inbox: "Select" turns on the checkboxes and the bulk bar, "Done" turns them off again */
  document.querySelectorAll('[data-action="select"]').forEach(function (b) {
    b.addEventListener("click", function () {
      var on = document.body.classList.toggle("selecting");
      if (!on) document.querySelectorAll('input[name="ids"], #all').forEach(function (c) { c.checked = false; });
    });
  });
  document.querySelectorAll('[data-action="reload"]').forEach(function (b) { b.addEventListener("click", function () { location.reload(); }); });

  /* reply and note boxes grow as you type */
  document.querySelectorAll("textarea[data-grow]").forEach(function (t) {
    var fit = function () { t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, window.innerHeight * 0.36) + "px"; };
    t.addEventListener("input", fit);
    fit();
  });

  var end = document.getElementById("end");
  if (end && location.hash === "#end") end.scrollIntoView();
})();
