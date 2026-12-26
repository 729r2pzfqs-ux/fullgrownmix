/* "Add your dog" form. The photo is redrawn smaller in the browser, which also
   leaves out location and camera data. */
(function () {
  "use strict";
  var form = document.getElementById("add");
  if (!form) return;
  var api = form.getAttribute("data-api"), rows = document.getElementById("a-weights");
  var msg = document.getElementById("a-msg"), send = document.getElementById("a-send"), more = document.getElementById("a-more");
  var KG = 0.45359237, WEEKS = { w: 1, m: 4.345, y: 52.14 };

  function say(text, bad) { msg.textContent = text; msg.className = bad ? "err" : ""; }
  function input(label, holder) {
    var el = document.createElement("input");
    el.type = "number"; el.step = "any"; el.min = "0.1"; el.required = true; el.inputMode = "decimal";
    el.placeholder = holder; el.setAttribute("aria-label", label);
    return el;
  }
  function select(label, opts) {
    var el = document.createElement("select");
    el.setAttribute("aria-label", label);
    opts.forEach(function (o) { el.add(new Option(o[1], o[0])); });
    return el;
  }
  function addRow() {
    var row = document.createElement("div");
    row.className = "wrow";
    row.appendChild(input("Age", "Age"));
    row.appendChild(select("Age unit", [["w", "weeks"], ["m", "months"], ["y", "years"]]));
    row.appendChild(input("Weight", "Weight"));
    var unit = select("Weight unit", [["lb", "lb"], ["kg", "kg"]]);
    unit.value = document.documentElement.getAttribute("data-unit") || "lb";
    row.appendChild(unit);
    rows.appendChild(row);
    more.hidden = rows.children.length >= 20;
  }
  function weights() {
    return Array.prototype.map.call(rows.children, function (r) {
      var c = r.children;
      return { weeks: parseFloat(c[0].value) * WEEKS[c[1].value], lb: parseFloat(c[2].value) / (c[3].value === "kg" ? KG : 1) };
    });
  }
  function shrink(file) {
    return createImageBitmap(file, { imageOrientation: "from-image" }).then(function (img) {
      var k = Math.min(1, 1400 / Math.max(img.width, img.height)), c = document.createElement("canvas");
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      var g = c.getContext("2d");
      g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);
      g.drawImage(img, 0, 0, c.width, c.height);
      return new Promise(function (ok, no) { c.toBlob(function (b) { b ? ok(b) : no(); }, "image/jpeg", 0.82); });
    }).catch(function () { throw new Error("This photo could not be opened. Try another one, or send the weights without a photo."); });
  }
  function done(r) {
    var url = location.origin + "/my-dog/#" + r.id + "." + r.key, p = document.createElement("p"), a = document.createElement("a");
    form.textContent = "";
    var h = document.createElement("h2");
    h.textContent = "Thank you!";
    p.textContent = "We will look at your dog before it goes on the site. Save this private link if you ever want to delete it:";
    a.href = url; a.textContent = url; a.style.wordBreak = "break-all";
    form.appendChild(h); form.appendChild(p); form.appendChild(a);
    form.scrollIntoView({ block: "center" });
  }

  document.addEventListener("units", function () {   /* rows with a weight keep their unit */
    Array.prototype.forEach.call(rows.children, function (r) {
      if (!r.children[2].value) r.children[3].value = document.documentElement.getAttribute("data-unit");
    });
  });
  more.addEventListener("click", addRow);
  addRow();
  var want = new URLSearchParams(location.search).get("mix"), mix = document.getElementById("a-mix");
  Array.prototype.forEach.call(mix.options, function (o) { if (o.value === want) mix.value = want; });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var data = new FormData(form), file = document.getElementById("a-photo").files[0];
    data.set("weights", JSON.stringify(weights()));
    data.set("consent", document.getElementById("a-ok").checked ? "yes" : "");
    send.disabled = true;
    say("Sending...");
    (file ? shrink(file) : Promise.resolve(null)).then(function (blob) {
      if (blob) data.set("photo", blob, "dog.jpg");
      return fetch(api + "/api/dogs", { method: "POST", body: data });
    }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.error); return j; });
    }).then(done).catch(function (err) {
      say(err instanceof TypeError ? "No connection. Please try again." : err.message, true);
      send.disabled = false;
      if (window.turnstile) window.turnstile.reset();
    });
  });
})();
