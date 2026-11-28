// Evidence explorer on the report page: a viewer for the scored frames (click or Enter, arrows
// to step, Esc to close), frames and timeline marks that light each other up, and a readout of
// the voice window under the pointer. Without this script the report shows the same evidence.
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
      s.addEventListener("pointerleave", function () { line.hidden = true; if (read) read.textContent = idle; });
    });
  });
})();
