// Trace page (S07): "Copy path" copies the path as text; "Print" opens the browser's print.
// S08: the "From" field gets up to 10 position and port labels as you type.
// Without this script the path text is still selectable, the browser can print the page and the
// "From" field takes full or partial labels.
document.addEventListener("click", function (event) {
  var copy = event.target.closest("[data-copy-path]");
  if (copy) {
    var text = document.querySelector("[data-path-text]");
    if (!text) return;
    var done = function () {
      copy.textContent = "Path copied";
      setTimeout(function () { copy.textContent = "Copy path"; }, 2000);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text.textContent.trim()).then(done, function () {
        selectText(text);
      });
    } else {
      selectText(text);
      try {
        if (document.execCommand("copy")) done();
      } catch (e) { /* the text stays selected for a manual copy */ }
    }
    return;
  }
  if (event.target.closest("[data-print]")) {
    window.print();
  }
});

function selectText(element) {
  var range = document.createRange();
  range.selectNodeContents(element);
  var selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
}

(function () {
  var field = document.getElementById("trace-from");
  var list = document.getElementById("trace-suggestions");
  if (!field || !list || !field.dataset.suggestUrl) return;
  var timer = null;
  var asked = "";
  field.addEventListener("input", function () {
    clearTimeout(timer);
    var text = field.value.trim();
    if (text.length < 2 || text === asked) return;
    timer = setTimeout(function () {
      asked = text;
      fetch(field.dataset.suggestUrl + "?q=" + encodeURIComponent(text), {
        headers: { "Accept": "application/json" },
        credentials: "same-origin",
      })
        .then(function (response) { return response.ok ? response.json() : { labels: [] }; })
        .then(function (data) {
          list.textContent = "";
          (data.labels || []).forEach(function (label) {
            var option = document.createElement("option");
            option.value = label;
            list.appendChild(option);
          });
        })
        .catch(function () { /* suggestions are optional */ });
    }, 200);
  });
})();
