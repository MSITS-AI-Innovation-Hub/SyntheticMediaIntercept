// Upload page enhancements: drag and drop, checks before upload, an upload
// progress bar and live analysis steps. Without this script the form posts
// normally and the browser waits for the report.
(function () {
  "use strict";
  var form = document.getElementById("upload-form");
  if (!form) return;
  var input = document.getElementById("media");
  var zone = document.getElementById("dropzone");
  var info = document.getElementById("file-info");
  var formError = document.getElementById("form-error");
  var progress = document.getElementById("progress");
  var bar = document.getElementById("upload-bar");
  var note = document.getElementById("progress-note");
  var progressError = document.getElementById("progress-error");
  var maxBytes = Number(form.dataset.maxBytes);
  var allowed = form.dataset.allowed.split(",");
  var order = ["upload", "hashed", "working_copy", "video", "audio", "report", "playback"];

  function size(n) {
    return n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
  }

  function problem(file) {
    if (!file) return "Choose a file to analyse.";
    var dot = file.name.lastIndexOf(".");
    var ext = dot < 0 ? "" : file.name.slice(dot).toLowerCase();
    if (allowed.indexOf(ext) < 0) return "That file type is not supported. Use " + allowed.join(", ") + ".";
    if (file.size > maxBytes) return "That file is " + size(file.size) + "; the limit is " + size(maxBytes) + ".";
    return "";
  }

  function showFile() {
    var file = input.files[0];
    info.textContent = file ? file.name + " · " + size(file.size) : "";
    var p = file ? problem(file) : "";
    formError.textContent = p;
    formError.hidden = !p;
  }

  ["dragenter", "dragover"].forEach(function (name) {
    zone.addEventListener(name, function (ev) { ev.preventDefault(); zone.classList.add("over"); });
  });
  ["dragleave", "drop"].forEach(function (name) {
    zone.addEventListener(name, function () { zone.classList.remove("over"); });
  });
  zone.addEventListener("drop", function (ev) {
    ev.preventDefault();
    if (ev.dataTransfer && ev.dataTransfer.files.length) {
      input.files = ev.dataTransfer.files;
      showFile();
    }
  });
  input.addEventListener("change", showFile);

  function mark(done, active) {
    order.forEach(function (key) {
      var li = progress.querySelector("li[data-step='" + key + "']");
      li.classList.toggle("done", done.indexOf(key) >= 0);
      li.classList.toggle("active", key === active);
      li.querySelector(".dot").textContent = done.indexOf(key) >= 0 ? "✓" : "";
    });
  }

  // What the audit log has recorded so far, filled in as each step lands.
  var factsBox = document.getElementById("facts");
  var elapsed = document.getElementById("elapsed");
  var shown = {};
  function band(x) { return x >= 0.5 ? "flag" : x >= 0.3 ? "warn" : "ok"; }
  function fact(key, label, build) {
    if (!factsBox || shown[key]) return;
    shown[key] = true;
    var dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = label; dt.className = dd.className = "new";
    build(dd);
    factsBox.appendChild(dt); factsBox.appendChild(dd);
    factsBox.hidden = false;
  }
  function text(node, value, cls) {
    var s = document.createElement("span");
    if (cls) s.className = cls;
    s.textContent = value;
    node.appendChild(s);
  }
  function score(node, x, what) {
    var dot = document.createElement("span");
    dot.className = "sdot " + band(x);
    dot.setAttribute("aria-hidden", "true");
    node.appendChild(dot);
    text(node, x.toFixed(3), "mono");
    text(node, " " + what);
  }
  function showFacts(f) {
    if (!f) return;
    if (f.sha256) fact("sha", "SHA-256", function (dd) { text(dd, f.sha256.slice(0, 24) + "\u2026", "mono"); });
    if (f.has_video !== undefined) fact("kind", "Contains", function (dd) {
      var kinds = [f.has_video ? "video" : "", f.has_audio ? "audio" : ""].filter(Boolean).join(" and ") || "no stream";
      text(dd, kinds + (f.duration_seconds ? ", " + Number(f.duration_seconds).toFixed(1) + " s" : ""));
    });
    if (f.working_copy_ok !== undefined) fact("copy", "Working copy", function (dd) {
      text(dd, f.working_copy_ok ? "verified: hashes match" : "hashes differ");
    });
    if (f.video) fact("video", "Face model", function (dd) { score(dd, f.video.score, "from " + f.video.frames + " frames"); });
    if (f.audio) fact("audio", "Voice model", function (dd) {
      score(dd, f.audio.score, "from " + f.audio.windows + " window" + (f.audio.windows === 1 ? "" : "s"));
    });
  }
  var started = 0, ticker = null;
  function tick() { if (elapsed) elapsed.textContent = ((Date.now() - started) / 1000).toFixed(1) + " s"; }

  function fail(message) {
    progressError.textContent = message + " ";
    var again = document.createElement("a");
    again.href = "/";
    again.textContent = "Start again";
    progressError.appendChild(again);
    progressError.hidden = false;
    mark([], null);
    if (ticker) clearInterval(ticker);
  }

  // A status check that keeps failing ends in a message, never an endless wait.
  var misses = 0;
  function poll(url) {
    fetch(url, { credentials: "same-origin", cache: "no-store" })
      .then(function (r) {
        if (r.status === 404) { var gone = new Error("gone"); gone.gone = true; throw gone; }
        if (!r.ok) throw new Error("status " + r.status);
        return r.json();
      })
      .then(function (s) {
        misses = 0;
        showFacts(s.facts);
        var done = ["upload"].concat(s.steps);
        if (s.state === "done") {
          order.forEach(function (key) {
            if (done.indexOf(key) < 0) progress.querySelector("li[data-step='" + key + "']").classList.add("skipped");
          });
          mark(done, null);
          note.textContent = "Done. Opening the report…";
          if (ticker) clearInterval(ticker);
          window.location.assign(s.report_url);
          return;
        }
        if (s.state === "failed") { fail("The analysis failed: " + s.error + "."); return; }
        var next = order.filter(function (key) { return done.indexOf(key) < 0; })[0];
        mark(done, next);
        note.textContent = s.steps.length ? "Analysing. Keep this page open." :
          "Waiting for the analyser (another file may be in progress).";
        setTimeout(function () { poll(url); }, 1500);
      })
      .catch(function (e) {
        misses += 1;
        if (e && e.gone) { fail("The analyser lost track of this upload."); return; }
        if (misses >= 10) { fail("Lost contact with the analyser."); return; }
        setTimeout(function () { poll(url); }, 3000);
      });
  }

  form.addEventListener("submit", function (ev) {
    var p = problem(input.files[0]);
    if (p) { ev.preventDefault(); formError.textContent = p; formError.hidden = false; return; }
    if (!window.XMLHttpRequest || !window.FormData || !window.fetch) return;  // plain form post
    ev.preventDefault();
    var xhr = new XMLHttpRequest();
    xhr.open("POST", "/analyze?mode=async");
    xhr.upload.onprogress = function (e) { if (e.lengthComputable) bar.value = e.loaded / e.total; };
    xhr.onload = function () {
      bar.value = 1;
      if (xhr.status === 202) { poll(JSON.parse(xhr.responseText).status_url); return; }
      var detail = "";
      try { detail = JSON.parse(xhr.responseText).detail; } catch (e) { detail = xhr.statusText; }
      fail("The upload was refused: " + detail + ".");
    };
    xhr.onerror = function () { fail("The upload did not reach the server."); };
    // A stalled connection would otherwise leave the page on "Uploading" for ever.
    xhr.timeout = 120000;
    xhr.ontimeout = function () { fail("The upload timed out."); };
    form.hidden = true;
    progress.hidden = false;
    started = Date.now();
    ticker = setInterval(tick, 100);
    mark([], "upload");
    xhr.send(new FormData(form));
  });
})();
