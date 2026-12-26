/* Deletes a dog with the private link. The key is after "#", so it is never
   sent to a server by just opening the page. */
(function () {
  "use strict";
  var box = document.getElementById("mine"), msg = document.getElementById("m-msg"), btn = document.getElementById("m-del");
  var m = location.hash.match(/^#([0-9a-f]{16})\.([0-9a-f]{32})$/);
  if (!box || !m) return;
  msg.textContent = "This deletes your dog's weights and photo. It cannot be undone.";
  btn.hidden = false;
  btn.addEventListener("click", function () {
    btn.disabled = true;
    fetch(box.getAttribute("data-api") + "/api/delete", {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ id: m[1], key: m[2] })
    }).then(function (r) { return r.json(); }).then(function (j) {
      msg.textContent = j.deleted ? "Deleted. Your dog disappears from the public pages at the next daily update." : j.error;
      btn.hidden = true;
    }).catch(function () { msg.textContent = "No connection. Please try again."; btn.disabled = false; });
  });
})();
