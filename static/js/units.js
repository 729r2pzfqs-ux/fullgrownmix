/* lb / kg switch. The page is written in pounds and inches; data-alt holds the
   other text. The choice is kept in this browser. Without a choice, the
   browser's own region decides, and pounds are used when it gives none. */
(function () {
  "use strict";
  var root = document.documentElement, unit = "lb", saved = null;
  function local() {
    var tag = navigator.language || "en-US", region = (tag.match(/-([A-Za-z]{2}|\d{3})(?=-|$)/) || [])[1];
    if (region) return /^(US|CA|LR|MM)$/i.test(region) ? "lb" : "kg";
    return /^en/i.test(tag) ? "lb" : "kg";
  }
  function set(next) {
    if (next !== unit) {
      document.querySelectorAll("[data-alt]").forEach(function (el) {
        var now = el.textContent;
        el.textContent = el.getAttribute("data-alt");
        el.setAttribute("data-alt", now);
      });
    }
    unit = next;
    root.setAttribute("data-unit", unit);
    document.querySelectorAll(".units button").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-unit") === unit));
    });
    document.dispatchEvent(new CustomEvent("units"));
  }
  try { saved = localStorage.getItem("unit"); } catch (e) { /* storage is blocked */ }
  set(saved === "lb" || saved === "kg" ? saved : local());
  document.querySelectorAll(".units button").forEach(function (b) {
    b.addEventListener("click", function () {
      set(b.getAttribute("data-unit"));
      try { localStorage.setItem("unit", unit); } catch (e) { /* storage is blocked */ }
    });
  });
})();
