// Starts a Kivy app with pyjs. config.json is written by kivy.tools.web.deploy:
// what to load and which file to start.

const $ = (id) => document.getElementById(id);

// python: the app dir is unpacked at /app (working dir, on sys.path). The app's
// main file returns once the app runs (App.run() does not block in the browser).
// _kivy_resize: the Kivy window as large as the stage.
const SETUP = `
import os, runpy, sys
os.environ.update(KIVY_NO_ARGS="1", KIVY_NO_FILELOG="1")
import pyjs
sys.path.insert(0, "/app")
os.chdir("/app")
pyjs.set_canvas(pyjs.js.document.getElementById("canvas"))

def _kivy_run(entry, width, height):
    os.environ.update(KCFG_GRAPHICS_WIDTH=str(width), KCFG_GRAPHICS_HEIGHT=str(height))
    sys.argv = [entry]
    runpy.run_path(entry, run_name="__main__")

def _kivy_resize(width, height):
    from kivy.base import EventLoop
    window = EventLoop.window
    if window is not None and tuple(window.system_size) != (width, height):
        window.system_size = width, height
`;

function showError(text) {
  $("status").textContent = text;
  $("loading").hidden = true;
}

async function main() {
  const config = await (await fetch("config.json", { cache: "no-cache" })).json();
  const absolute = (url) => new URL(url, location.href).href;
  const stage = $("stage");
  const size = () => `${Math.max(1, stage.clientWidth)}, ${Math.max(1, stage.clientHeight)}`;

  const { initializePyjsRuntime } = await import(absolute(config.pyjs));
  const pyjs = await initializePyjsRuntime({
    urls: config.urls.map(absolute),
    archives: config.archives.map(({ url, path }) => ({ url: absolute(url), path, cache: true })),
    onProgress: ({ item, phase, done, total }) => {
      $("loading-step").textContent = `${phase} ${item.split("/").pop()}…`;
      if (phase === "download" && total) $("loading-bar").style.width = `${Math.round((100 * done) / total)}%`;
    },
  });
  globalThis.pyjs = pyjs; // for the browser console

  await pyjs.runPythonAsync(SETUP);
  await pyjs.runPythonAsync(`_kivy_run(${JSON.stringify(config.main)}, ${size()})`);
  $("loading").hidden = true;
  console.info("kivy running:", config.main);
  $("canvas").focus({ preventScroll: true }); // keys go to the app
  new ResizeObserver(() => pyjs.runPython(`_kivy_resize(${size()})`)).observe(stage);
  await pyjs.saveBytecode(); // faster start on the next visit
}

main().catch((e) => {
  console.error(e);
  showError(`error: ${e?.message ?? e}`);
});
