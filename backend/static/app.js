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
  var order = ["upload", "hashed", "working_copy", "video", "audio", "report"];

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

  function fail(message) {
    progressError.textContent = message + " ";
    var again = document.createElement("a");
    again.href = "/";
    again.textContent = "Start again";
    progressError.appendChild(again);
    progressError.hidden = false;
    mark([], null);
  }

  function poll(url) {
    fetch(url, { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("status " + r.status); return r.json(); })
      .then(function (s) {
        var done = ["upload"].concat(s.steps);
        if (s.state === "done") {
          order.forEach(function (key) {
            if (done.indexOf(key) < 0) progress.querySelector("li[data-step='" + key + "']").classList.add("skipped");
          });
          mark(done, null);
          note.textContent = "Done. Opening the report…";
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
      .catch(function () { setTimeout(function () { poll(url); }, 3000); });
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
    form.hidden = true;
    progress.hidden = false;
    mark([], "upload");
    xhr.send(new FormData(form));
  });
})();
