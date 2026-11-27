// Theme, hash copy buttons and print. Loaded in <head>, not deferred, so the theme is
// set before the page paints. Without this script the page follows the device's light or
// dark setting, and the buttons stay hidden.
(function () {
  "use strict";
  var root = document.documentElement;
  var key = "dt-theme";
  var stored = null;
  try { stored = localStorage.getItem(key); } catch (e) { /* storage blocked: follow the device */ }
  var prefersLight = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)");
  function system() { return prefersLight && prefersLight.matches ? "light" : "dark"; }
  root.dataset.theme = stored === "light" || stored === "dark" ? stored : system();
  root.classList.add("js");
  if (prefersLight && prefersLight.addEventListener) {
    prefersLight.addEventListener("change", function () { if (!stored) root.dataset.theme = system(); });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      button.hidden = false;
      button.addEventListener("click", function () {
        stored = root.dataset.theme === "light" ? "dark" : "light";
        root.dataset.theme = stored;
        try { localStorage.setItem(key, stored); } catch (e) { /* not remembered; still switched */ }
      });
    });
    document.querySelectorAll("[data-copy]").forEach(function (button) {
      if (!navigator.clipboard) return;
      button.hidden = false;
      button.addEventListener("click", function () {
        navigator.clipboard.writeText(button.getAttribute("data-copy")).then(function () {
          button.textContent = "Copied";
          setTimeout(function () { button.textContent = "Copy"; }, 1500);
        });
      });
    });
    document.querySelectorAll("[data-print]").forEach(function (button) {
      button.hidden = false;
      button.addEventListener("click", function () { window.print(); });
    });
    // Long error-rate tables start folded on screen. The page itself has them open, so a saved
    // copy or a page without this script shows everything, and printing opens them again.
    var folds = Array.prototype.slice.call(document.querySelectorAll("details.fold"));
    folds.forEach(function (d) { d.open = false; });
    function openTarget() {
      var t = location.hash && document.getElementById(location.hash.slice(1));
      for (; t; t = t.parentElement) { if (t.tagName === "DETAILS") t.open = true; }
    }
    openTarget();
    window.addEventListener("hashchange", openTarget);
    var wasOpen = [];
    window.addEventListener("beforeprint", function () {
      wasOpen = folds.map(function (d) { return d.open; });
      folds.forEach(function (d) { d.open = true; });
    });
    window.addEventListener("afterprint", function () {
      folds.forEach(function (d, i) { d.open = wasOpen[i]; });
    });
  });
})();
