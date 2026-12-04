// Evidence explorer on the report page: a viewer for the scored frames (click or Enter, arrows
// to step, Esc to close), frames and timeline marks that light each other up, a readout of
// the voice window under the pointer, and a player whose playhead runs along all of them.
// Without this script the report shows the same evidence and the player still plays.
(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    var frames = Array.prototype.slice.call(document.querySelectorAll(".frames .frame"));
    var marks = Array.prototype.slice.call(document.querySelectorAll(".timeline rect[data-lane='video']"));
    var near = function (a, b) { return Math.abs(parseFloat(a) - parseFloat(b)) < 0.06; };

    function highlight(t) {
      frames.forEach(function (f) { f.classList.toggle("hl", t != null && near(f.dataset.t, t)); });
      marks.forEach(function (m) { m.classList.toggle("tl-hl", t != null && near(m.dataset.t, t)); });
    }

    var player = document.getElementById("player");
    var media = player ? player.querySelector(".pl-media") : null;
    var reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var seek = function () {};

    var box = null, at = 0, opener = null;
    function build() {
      box = document.createElement("div");
      box.className = "lb";
      box.hidden = true;
      box.setAttribute("role", "dialog");
      box.setAttribute("aria-modal", "true");
      box.setAttribute("aria-label", "Frame viewer");
      var prev = button("lb-prev", "Previous frame", "‹");
      var next = button("lb-next", "Next frame", "›");
      var close = button("lb-close", "Close", "×");
      var fig = document.createElement("figure");
      fig.appendChild(document.createElement("img"));
      fig.appendChild(document.createElement("figcaption"));
      box.appendChild(prev); box.appendChild(fig); box.appendChild(next); box.appendChild(close);
      if (media) {
        var play = button("lb-play", "Play the file from this frame", "▶ Play from here");
        play.addEventListener("click", function () {
          var t = parseFloat(frames[at].dataset.t) || 0;
          hide();
          seek(t, true);
          player.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
        });
        box.appendChild(play);
      }
      prev.addEventListener("click", function () { show(at - 1); });
      next.addEventListener("click", function () { show(at + 1); });
      close.addEventListener("click", hide);
      box.addEventListener("click", function (e) { if (e.target === box) hide(); });
      document.addEventListener("keydown", function (e) {
        if (box.hidden) return;
        if (e.key === "Escape") hide();
        else if (e.key === "ArrowLeft") show(at - 1);
        else if (e.key === "ArrowRight") show(at + 1);
      });
      document.body.appendChild(box);
    }
    function button(cls, label, text) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "lb-btn " + cls; b.setAttribute("aria-label", label); b.textContent = text;
      return b;
    }
    function show(i) {
      at = (i + frames.length) % frames.length;
      var f = frames[at], img = f.querySelector("img"), cap = f.querySelector("figcaption");
      var fig = box.querySelector("figure");
      fig.className = f.className.replace(/\b(frame|hl)\b/g, "").trim();
      fig.querySelector("img").src = img.src;
      fig.querySelector("img").alt = img.alt;
      var spans = cap ? cap.children : [];
      fig.querySelector("figcaption").textContent = "";
      var left = document.createElement("span"), right = document.createElement("b");
      left.textContent = "Frame " + (at + 1) + " of " + frames.length + (spans[0] ? " · " + spans[0].textContent : "");
      right.textContent = spans[1] ? "score " + spans[1].textContent : "";
      fig.querySelector("figcaption").appendChild(left);
      fig.querySelector("figcaption").appendChild(right);
      highlight(f.dataset.t);
    }
    function open(i) {
      if (!box) build();
      opener = frames[i];  // focus returns to the frame that was opened, however it was opened
      box.hidden = false;
      document.body.classList.add("lb-open");
      show(i);
      box.querySelector(".lb-close").focus();
    }
    function hide() {
      box.hidden = true;
      document.body.classList.remove("lb-open");
      highlight(null);
      if (opener && opener.focus) opener.focus();
    }

    frames.forEach(function (f, i) {
      f.setAttribute("role", "button");
      f.setAttribute("aria-label", "Enlarge " + (f.querySelector("img") || {}).alt);
      f.addEventListener("click", function () { open(i); });
      f.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(i); }
      });
      f.addEventListener("mouseenter", function () { highlight(f.dataset.t); });
      f.addEventListener("mouseleave", function () { highlight(null); });
    });
    marks.forEach(function (m) {
      m.addEventListener("mouseenter", function () { highlight(m.dataset.t); });
      m.addEventListener("mouseleave", function () { highlight(null); });
      m.addEventListener("click", function () {
        for (var i = 0; i < frames.length; i++) if (near(frames[i].dataset.t, m.dataset.t)) { open(i); return; }
      });
    });

    // Voice: the window under the pointer and its score.
    document.querySelectorAll(".scrub").forEach(function (s) {
      var secs = parseFloat(s.dataset.seconds) || 1, wins = [];
      try { wins = JSON.parse(s.dataset.windows || "[]"); } catch (e) { wins = []; }
      var read = s.parentNode.querySelector(".scrub-read");
      var idle = "Point at the waveform to read the score of that moment's window.";
      if (read) read.textContent = idle;
      var line = document.createElement("span");
      line.className = "ph"; line.hidden = true;
      s.appendChild(line);
      s.addEventListener("pointermove", function (e) {
        var r = s.getBoundingClientRect();
        var f = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), t = f * secs;
        line.style.left = (f * 100) + "%"; line.hidden = false;
        var w = wins.filter(function (x) { return t >= x[0] && t < x[1]; })[0];
        if (read) read.textContent = t.toFixed(1) + " s · " + (w
          ? "window " + w[0].toFixed(1) + "–" + w[1].toFixed(1) + " s scored " + w[2].toFixed(3) + (w[2] >= 0.5 ? " (0.5 or above)" : "")
          : "not in a scored window");
      });
      s.addEventListener("pointerleave", function () { line.hidden = true; if (read) read.textContent = idle; sync(); });
    });

    // Player: one clock for the video or audio, the score bars under it, the timeline, the frames
    // and the waveform. While it plays, each shows where the file is and what was scored there.
    function sync() {}
    if (!media) return;
    var track = player.querySelector(".pl-track");
    var end = track ? parseFloat(track.dataset.end) || 1 : 1;
    var segs = {};
    try { segs = JSON.parse(track ? track.dataset.segs : "{}") || {}; } catch (e) { segs = {}; }
    var heads = Array.prototype.slice.call(player.querySelectorAll(".pl-ph"));
    var bars = Array.prototype.slice.call(player.querySelectorAll(".pl-bar i"));
    var chips = Array.prototype.slice.call(player.querySelectorAll(".pl-chip"));
    var clock = player.querySelector(".pl-t"), now = player.querySelector(".pl-now");
    if (now) now.hidden = false;
    var tl = document.querySelector(".tl-wrap"), tlLine = null;
    if (tl) { tlLine = document.createElement("span"); tlLine.className = "ph"; tlLine.hidden = true; tl.appendChild(tlLine); }
    var started = false, lastFrame = null;
    var band = function (x) { return x >= 0.5 ? "flag" : x >= 0.3 ? "warn" : "ok"; };
    // The trained face model scores single frames (0.04 s each), so between them the latest
    // scored frame is the one to show. Voice windows run end to end, so the current one is.
    var points = {};
    Object.keys(segs).forEach(function (k) {
      points[k] = segs[k].length > 0 && segs[k].every(function (r) { return r[1] - r[0] < 0.25; });
    });
    var within = function (rows, t, latest) {
      var last = null;
      for (var i = 0; i < rows.length; i++) {
        if (t >= rows[i][0] && t < rows[i][1]) return rows[i];
        if (latest && rows[i][0] <= t) last = rows[i];
      }
      return last;
    };

    sync = function () {
      if (!started) return;
      var t = media.currentTime || 0, f = Math.min(1, Math.max(0, t / end));
      heads.forEach(function (h) { h.style.left = (f * 100) + "%"; h.hidden = false; });
      if (clock) clock.textContent = t.toFixed(1) + " s";
      var cur = {};
      chips.forEach(function (c) {
        var lane = c.dataset.lane, w = within(segs[lane] || [], t, points[lane]);
        cur[lane] = w;
        c.className = "pl-chip" + (w ? " " + band(w[2]) : "");
        c.querySelector("span").textContent = c.dataset.name + (w && points[lane] ? " · frame at " + w[0].toFixed(1) + " s" : "");
        // Before a frame model's first frame nothing is scored yet; a gap between voice windows, or
        // the end of a file past the last window, was never scored.
        c.querySelector("b").textContent = w ? w[2].toFixed(3) : points[lane] ? "not scored yet" : "not scored here";
      });
      bars.forEach(function (b) {
        var w = cur[b.parentNode.dataset.lane];
        b.classList.toggle("on", !!w && Math.abs(parseFloat(b.dataset.a) - w[0]) < 0.006);
      });
      if (tlLine) {
        var tlEnd = parseFloat(tl.dataset.end) || end;
        tlLine.style.left = ((70 + Math.min(1, t / tlEnd) * 920) / 10) + "%";
        tlLine.hidden = false;
      }
      document.querySelectorAll(".scrub").forEach(function (s) {
        var ph = s.querySelector(".ph"), secs = parseFloat(s.dataset.seconds) || end;
        if (ph && !s.matches(":hover")) { ph.style.left = (Math.min(1, t / secs) * 100) + "%"; ph.hidden = false; }
      });
      var v = cur.video, ft = v ? v[0].toFixed(2) : null;
      if (ft !== lastFrame) { lastFrame = ft; highlight(ft); }
    };
    seek = function (t, play) {
      started = true;
      try { media.currentTime = Math.max(0, t); } catch (e) { /* not seekable yet */ }
      if (play) { var p = media.play(); if (p && p.catch) p.catch(function () {}); }
      sync();
    };

    var raf = null;
    var loop = function () { sync(); raf = media.paused ? null : requestAnimationFrame(loop); };
    media.addEventListener("play", function () { started = true; if (!raf) raf = requestAnimationFrame(loop); });
    ["timeupdate", "seeked", "pause", "ended"].forEach(function (ev) {
      media.addEventListener(ev, function () { if (ev !== "timeupdate" || media.paused) { started = true; sync(); } });
    });

    // Tap or drag along a score bar to move through the file.
    player.querySelectorAll(".pl-bar").forEach(function (bar) {
      var to = function (e) {
        var r = bar.getBoundingClientRect();
        seek(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * end, false);
      };
      bar.addEventListener("pointerdown", function (e) {
        to(e);
        if (bar.setPointerCapture) bar.setPointerCapture(e.pointerId);
        var move = function (ev) { to(ev); };
        var up = function () { bar.removeEventListener("pointermove", move); bar.removeEventListener("pointerup", up); };
        bar.addEventListener("pointermove", move);
        bar.addEventListener("pointerup", up);
      });
    });
    // Space or K plays and pauses when the player has focus, like most video sites.
    player.addEventListener("keydown", function (e) {
      if (e.target === media) return;
      if (e.key === "k" || e.key === "K") { e.preventDefault(); if (media.paused) media.play(); else media.pause(); }
    });
  });
})();
