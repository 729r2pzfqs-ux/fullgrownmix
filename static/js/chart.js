/* Growth charts: hover readout, and a marker for the dog in the calculator. */
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";
  var KG = 0.45359237;
  function metric() { return document.documentElement.getAttribute("data-unit") === "kg"; }
  function unit() { return metric() ? " kg" : " lb"; }
  function fmt(v) { if (metric()) v *= KG; return v < 10 ? String(Math.round(v * 10) / 10) : String(Math.round(v)); }

  document.querySelectorAll(".chart").forEach(function (fig) {
    var C = JSON.parse(fig.getAttribute("data-chart")), b = C.box;
    var svg = fig.querySelector("svg"), hover = svg.querySelector(".hover"), tip = fig.querySelector(".tip");
    var line = hover.querySelector("line"), dot = hover.querySelector("circle"), mine = svg.querySelector(".mine");
    var x = function (a) { return b[2] + (a - 2) / 22 * (b[0] - b[2] - b[3]); };
    var y = function (v) { return b[4] + (1 - v / C.ymax) * (b[1] - b[4] - b[5]); };
    function frac(a) {
      for (var i = 1; i < C.ages.length; i++) if (a <= C.ages[i]) {
        return C.f[i - 1] + (C.f[i] - C.f[i - 1]) * (a - C.ages[i - 1]) / (C.ages[i] - C.ages[i - 1]);
      }
      return 1;
    }
    svg.addEventListener("pointermove", function (e) {
      var box = svg.getBoundingClientRect(), k = box.width / b[0];
      var a = 2 + ((e.clientX - box.left) / k - b[2]) / (b[0] - b[2] - b[3]) * 22;
      a = Math.round(Math.max(2, Math.min(24, a)));
      var f = frac(a), mid = (C.lo + C.hi) / 2 * f;
      line.setAttribute("x1", x(a)); line.setAttribute("x2", x(a));
      dot.setAttribute("cx", x(a)); dot.setAttribute("cy", y(mid));
      hover.removeAttribute("hidden"); tip.hidden = false;
      tip.textContent = "";
      var strong = document.createElement("b");
      strong.textContent = fmt(C.lo * f) + " to " + fmt(C.hi * f) + unit();
      tip.appendChild(strong);
      tip.appendChild(document.createTextNode(a + " months, middle " + fmt(mid) + unit()));
      var left = x(a) * k + 24;
      if (left + tip.offsetWidth > fig.clientWidth) left = x(a) * k - tip.offsetWidth - 4;
      tip.style.left = Math.max(4, left) + "px";
    });
    svg.addEventListener("pointerleave", function () { hover.setAttribute("hidden", ""); tip.hidden = true; });

    document.addEventListener("puppy", function (e) {
      var d = e.detail;
      mine.textContent = "";
      if (!d.age || d.range !== C.lo + "," + C.hi || d.lb > C.ymax) return;
      var a = Math.min(24, d.age), c = document.createElementNS(NS, "circle"), t = document.createElementNS(NS, "text");
      c.setAttribute("cx", x(a)); c.setAttribute("cy", y(d.lb)); c.setAttribute("r", 7);
      t.textContent = "Your dog";
      t.setAttribute("x", x(a) + (a > 18 ? -12 : 12)); t.setAttribute("y", y(d.lb) - 10);
      if (a > 18) t.setAttribute("text-anchor", "end");
      mine.appendChild(c); mine.appendChild(t);
    });
  });
})();
