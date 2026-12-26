/* Two-breed size estimator: the average of the parents' typical adult weights. */
(function () {
  "use strict";
  var form = document.getElementById("est");
  if (!form) return;
  var D = JSON.parse(form.getAttribute("data-model")), KG = 0.45359237;
  var a = document.getElementById("e-a"), b = document.getElementById("e-b");
  var big = document.getElementById("e-big"), txt = document.getElementById("e-txt"), link = document.getElementById("e-link");
  function avg(p, q) { return [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]; }
  function metric() { return document.documentElement.getAttribute("data-unit") === "kg"; }
  function n(v) { if (metric()) v *= KG; return v < 10 ? Math.round(v * 2) / 2 : Math.round(v); }
  function rng(r) { return n(r[0]) + " to " + n(r[1]) + (metric() ? " kg" : " lb"); }
  function mid(r) { return (r[0] + r[1]) / 2; }
  function at(c, share) {
    var f = D.f[c];
    for (var i = 1; i < f.length; i++) if (f[i] >= share) {
      return Math.round(D.ages[i - 1] + (D.ages[i] - D.ages[i - 1]) * (share - f[i - 1]) / (f[i] - f[i - 1]));
    }
  }
  function run() {
    var p = D.b[a.value], q = D.b[b.value], f = avg(p.f, q.f), m = avg(p.m, q.m);
    var all = [Math.min(f[0], m[0]), Math.max(f[1], m[1])], c = 1;
    while (mid(all) * KG >= D.tops[c - 1]) c++;
    big.textContent = rng(all);
    var s = rng(f) === rng(m) ? "Expected adult weight, males and females alike. "
      : "Expected adult weight: females " + rng(f) + ", males " + rng(m) + ". ";
    s += "Half grown at about " + at(c, 0.5) + " months, 95% at about " + at(c, 0.95) + " months.";
    var x = mid([mid(p.f), mid(p.m)]), y = mid([mid(q.f), mid(q.m)]);
    if (Math.max(x, y) / Math.min(x, y) >= 2.5) {
      s += " The parents are very different in size, so a puppy can end up far from the middle.";
    }
    txt.textContent = s;
    link.textContent = "";
    var k = D.k[[a.value, b.value].sort().join("+")];
    if (k) {
      var el = document.createElement("a");
      el.href = "/" + k[1] + "/";
      el.textContent = "This mix has its own page: " + k[0];
      link.appendChild(el);
    }
  }
  a.addEventListener("change", run);
  b.addEventListener("change", run);
  document.addEventListener("units", run);
  form.addEventListener("submit", function (e) { e.preventDefault(); });
  run();
})();
