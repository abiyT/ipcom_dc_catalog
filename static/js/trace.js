// Trace page (S07): "Copy path" copies the path as text; "Print" opens the browser's print.
// Without this script the path text is still selectable and the browser can print the page.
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
