// Runs Python and OpenCV in a background thread, so the page never freezes.
// All image processing is in python/pipeline.py. This file only passes images
// to it and passes the results back.
import { loadPyodide } from "./vendor/pyodide/pyodide.mjs";

const status = (text) => postMessage({ type: "status", text });

async function start() {
  status("Starting Python…");
  const py = await loadPyodide();
  status("Loading OpenCV…");
  await py.loadPackage("opencv-python", { messageCallback: () => {} });
  status("Loading the pipeline…");
  for (const name of ["pipeline.py", "web.py"]) {
    const response = await fetch(`./python/${name}`, { cache: "no-cache" });
    if (!response.ok) throw new Error(`Could not load ${name}`);
    py.FS.writeFile(name, await response.text());
  }
  return py.pyimport("web");
}

const ready = start();
ready.then(
  () => postMessage({ type: "ready" }),
  (error) => postMessage({ type: "failed", text: String(error.message || error) }),
);

onmessage = async ({ data }) => {
  try {
    const web = await ready;
    const { id, pixels, width, height, mask, settings } = data;
    // Pyodide turns undefined into Python's None (null becomes a different object).
    const proxy = web.process(pixels, width, height, mask ?? undefined, JSON.stringify(settings));
    const [report, ...images] = proxy.toJs();
    proxy.destroy();
    postMessage({ type: "result", id, report: JSON.parse(report), images });
  } catch (error) {
    postMessage({ type: "error", id: data.id, text: String(error.message || error) });
  }
};
