/* Live password checklist (WF-01 State B): counts characters as the user types.
   Markup: <input data-password-checklist="LIST_ID"> and <ul id="LIST_ID"> with
   <li data-rule="length" data-min="12">. No external code; works without it too. */
(function () {
  "use strict";

  function update(input, list) {
    var length = input.value.length;
    list.querySelectorAll('[data-rule="length"]').forEach(function (item) {
      var min = parseInt(item.getAttribute("data-min"), 10) || 12;
      var met = length >= min;
      item.classList.toggle("met", met);
      item.querySelector(".check-mark").textContent = met ? "✓" : "○";
      item.querySelector(".check-text").textContent =
        "At least " + min + " characters" + (met ? "" : " (" + length + " so far)");
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-password-checklist]").forEach(function (input) {
      var list = document.getElementById(input.getAttribute("data-password-checklist"));
      if (!list) {
        return;
      }
      input.addEventListener("input", function () {
        update(input, list);
      });
      update(input, list);
    });
  });
})();
