/* Puppy weight calculator: adult weight = weight today / share of adult weight
   at that age. Curves come from data-model (see /methodology/). */
(function () {
  "use strict";
  var form = document.getElementById("calc");
  if (!form) return;
  var M = JSON.parse(form.getAttribute("data-model"));
  var KG = 0.45359237, WEEKS = 4.345;
  var $ = function (id) { return document.getElementById(id); };
  var kind = $("c-kind"), age = $("c-age"), ageu = $("c-ageu"), w = $("c-w"), wu = $("c-wu"), big = $("c-big"), txt = $("c-txt");

  function cls(lb) {
    for (var i = 0; i < M.tops.length; i++) if (lb * KG < M.tops[i]) return i + 1;
    return M.tops.length;
  }
  function frac(c, a) {
    var f = M.f[c], n = M.ages.length;
    if (a >= M.ages[n - 1]) return 1;
    for (var i = 1; i < n; i++) if (a <= M.ages[i]) {
      return f[i - 1] + (f[i] - f[i - 1]) * (a - M.ages[i - 1]) / (M.ages[i] - M.ages[i - 1]);
    }
  }
  function margin(a) {
    var t = [[2, 0.30], [3, 0.22], [4, 0.15], [5, 0.13], [6, 0.11], [7, 0.10], [12, 0.10], [15, 0.06], [24, 0.05]];
    if (a >= 24) return 0.05;
    for (var i = 1; i < t.length; i++) if (a <= t[i][0]) {
      return t[i - 1][1] + (t[i][1] - t[i - 1][1]) * (a - t[i - 1][0]) / (t[i][0] - t[i - 1][0]);
    }
  }
  /* No mix chosen: take the size group whose own estimate falls inside it,
     else the group where it misses by least. */
  function free(lb, a) {
    var best = null, miss = Infinity;
    for (var c = 1; c <= M.tops.length; c++) {
      var est = lb / frac(c, a), k = est * KG, lo = c > 1 ? M.tops[c - 2] : 0, hi = M.tops[c - 1];
      var d = k < lo ? lo / k - 1 : k > hi ? k / hi - 1 : 0;
      if (d < miss) { miss = d; best = est; }
    }
    return best;
  }
  function show(v, u) {
    v = u === "kg" ? v * KG : v;
    return v < 10 ? String(Math.round(v * 10) / 10) : String(Math.round(v));
  }

  function run() {
    var a = parseFloat(age.value), lb = parseFloat(w.value), u = wu.value;
    var range = (kind ? kind.value : form.getAttribute("data-range")) || "";
    var event = { age: null };
    if (!(a > 0) || !(lb > 0)) {
      big.textContent = "?";
      txt.textContent = "Enter your puppy's age and weight to see an estimated adult weight.";
    } else {
      if (ageu.value === "w") a = a / WEEKS;
      if (u === "kg") lb = lb / KG;
      if (a < 1.75) {
        big.textContent = "?";
        txt.textContent = "Too early to tell. Come back when the puppy is 8 weeks old.";
      } else {
        a = Math.max(2, a);
        var est;
        if (range) {
          var r = range.split(",").map(Number);
          est = lb / frac(cls((r[0] + r[1]) / 2), a);
        } else est = free(lb, a);
        var m = margin(a), lo = est * (1 - m), hi = est * (1 + m), s;
        big.textContent = show(est, u) + " " + u;
        s = a >= 24 ? "Your dog is full grown, so this is close to its adult weight."
          : "Estimated adult weight. Most likely between " + show(lo, u) + " and " + show(hi, u) + " " + u + ".";
        if (range && a < 24) {
          if (lo > r[1]) s += " That is above the usual range for this mix.";
          else if (hi < r[0]) s += " That is below the usual range for this mix.";
        }
        if (a < 3) s += " At this age the estimate is still rough.";
        txt.textContent = s;
        event = { age: a, lb: lb, range: range };
      }
    }
    document.dispatchEvent(new CustomEvent("puppy", { detail: event }));
  }
  [kind, age, ageu, w, wu].forEach(function (el) { if (el) { el.addEventListener("input", run); el.addEventListener("change", run); } });
  /* The site switch also sets the unit here and converts a weight already typed in. */
  function site() {
    var u = document.documentElement.getAttribute("data-unit") || "lb", v = parseFloat(w.value);
    if (u === wu.value) return;
    if (v > 0) w.value = Math.round((u === "kg" ? v * KG : v / KG) * 10) / 10;
    wu.value = u;
    run();
  }
  document.addEventListener("units", site);
  form.addEventListener("submit", function (e) { e.preventDefault(); });
  window.addEventListener("load", function () { site(); run(); });
})();
