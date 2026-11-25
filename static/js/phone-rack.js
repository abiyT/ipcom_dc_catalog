// Phone rack page (S10, WF-16 note 3): "Jump to U or panel" opens the chosen panel in place.
// Without this script the form still works: it reloads the page with ?open=<panel>.
(function () {
  "use strict";
  var form = document.querySelector("form[data-jump]");
  if (!form) return;
  var select = form.querySelector("select");

  function jump(code) {
    var item = document.getElementById(code);
    if (!item) return false;
    var details = item.querySelector("details");
    if (details) details.open = true;
    item.dataset.open = "1";
    item.scrollIntoView({ block: "start" });
    var summary = item.querySelector("summary");
    if (summary) summary.focus({ preventScroll: true });
    try {
      var url = new URL(window.location.href);
      url.searchParams.set("open", code);
      url.hash = code;
      window.history.replaceState(null, "", url);
    } catch (e) {
      /* the page still works without updating the address */
    }
    return true;
  }

  form.addEventListener("submit", function (event) {
    if (jump(select.value)) event.preventDefault();
  });
  select.addEventListener("change", function () {
    jump(select.value);
  });
})();
