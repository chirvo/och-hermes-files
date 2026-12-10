/* The dashboard mounts this module when the Files tab is selected.
 *
 * The page itself is served by the plugin at /api/plugins/hermes-files/ui/ and
 * rendered in an iframe: the plugin owns its own HTML, CSS and state, so a
 * dashboard theme change or a new dashboard version cannot break it, and the
 * same page works standalone (that is how it is tested).
 */
(function mountHermesFiles() {
  var SRC = "/api/plugins/hermes-files/ui/index.html";
  function mount() {
    if (document.getElementById("hermes-files-frame")) return;
    var root = document.querySelector("[data-hermes-plugin-root]") || document.querySelector("main") || document.body;
    var frame = document.createElement("iframe");
    frame.id = "hermes-files-frame";
    frame.src = SRC;
    frame.title = "Files and secrets";
    frame.style.cssText = "width:100%;height:100%;min-height:70vh;border:0;background:transparent";
    root.appendChild(frame);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();
