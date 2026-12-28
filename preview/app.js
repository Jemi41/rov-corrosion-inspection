// The page: loads images, sends them to worker.js, and draws the results.

const $ = (id) => document.getElementById(id);

const STEPS = [
  ["Original", "The photo as the camera saw it, scaled down so its longest side is at most 800 pixels."],
  ["Colour corrected", "Colour processing. Water absorbs red first, so red is rebuilt using green as a guide. Gray-world balancing then removes the overall blue-green cast."],
  ["Noise removed", "Restoration. A median filter removes specks and floating particles while keeping edges sharper than averaging would. The change is small, so look closely."],
  ["Dehazed", "Restoration. The dark channel prior estimates how much haze covers each area, then the haze model I = J·t + A·(1 − t) is solved for the clear image J."],
  ["Enhanced", "Enhancement. CLAHE equalises lightness block by block. Colour is left alone, because the rust detection depends on it. The outlines show the detection on each image."],
];

// [setting, label, min, max, step, what it does]
const CONTROLS = [
  ["red_strength", "Red restored", 0, 1, 0.05, "Too much creates false red patches."],
  ["haze_strength", "Haze removed", 0, 1, 0.05, "Too much makes the image dark and noisy."],
  ["clahe_clip", "Local contrast", 1, 6, 0.5, "Higher shows more detail and more noise."],
  ["hue_high", "Rust hue limit", 5, 35, 1, "Red is 0, orange about 15, yellow about 30."],
  ["sat_min", "Minimum saturation", 20, 200, 5, "Raise it if sand or grey areas are outlined."],
  ["min_area_percent", "Smallest region (% of image)", 0, 1, 0.05, "Regions smaller than this are ignored."],
];
const DEFAULTS = { red_strength: 1, haze_strength: 0.8, clahe_clip: 2, hue_high: 20, sat_min: 110, min_area_percent: 0.05 };

const settings = { ...DEFAULTS };
let photo = null;      // { name, canvas, mask }
let result = null;     // latest answer from Python
let step = 4;          // which step is shown on the right
let engine = "loading";
let latest = 0;        // number of the newest request
let busy = false, again = false;
let pick = 0;          // number of the newest image choice

// Browsers keep old copies of files for a while. Raise this number here and in
// index.html after changing a file, so visitors never mix old and new versions.
const VERSION = 10;
const ROOT = "../";     // where worker.js, python/ and samples/ are
let worker = null;
const say = (text) => { $("notice").textContent = text; };

// Python is a large download, so it starts only when the visitor is close to the tool.
function startPython() {
  if (worker) return;
  worker = new Worker(`${ROOT}worker.js?v=${VERSION}`, { type: "module" });
  worker.onmessage = receive;
  worker.onerror = () => {
    engine = "failed";
    say("Python could not start in this browser. Try the latest Chrome, Edge, Safari or Firefox.");
  };
}

function receive({ data }) {
  if (data.type === "status") return say(`${data.text} The first visit downloads about 27 MB.`);
  if (data.type === "ready") { engine = "ready"; return process(); }
  if (data.type === "failed") {
    engine = "failed";
    return say(`Python could not start: ${data.text}. Reload the page, or try the latest Chrome, Edge or Firefox.`);
  }
  busy = false;
  if (again) { again = false; return process(); }
  if (data.id !== latest) return;
  if (data.type === "error") {
    console.error(data.text);
    return say("This image could not be processed. Reload the page and try again, or use another photo.");
  }
  say("");
  result = data;
  drawSteps();
  drawStage();
  drawTables();
  if (photo.fresh) { photo.fresh = false; sweep(); }
}

// Only one image is processed at a time. Changes made meanwhile are combined.
function process() {
  if (engine !== "ready" || !photo) return;
  if (busy) { again = true; return; }
  busy = true;
  say("Processing…");
  const { canvas, mask } = photo;
  const read = (c) => c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
  worker.postMessage({
    id: ++latest, pixels: read(canvas), width: canvas.width, height: canvas.height,
    mask: mask && read(mask), settings,
  });
}

// Loading images ------------------------------------------------------------

// Very large photos are reduced to 1600 px here to save memory. Python then
// does the real scaling step, to 800 px.
async function toCanvas(source, size) {
  const blob = source instanceof Blob ? source : await fetch(source).then((r) => {
    if (!r.ok) throw new Error(r.status);
    return r.blob();
  });
  const bitmap = await createImageBitmap(blob);
  const s = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = size?.width ?? Math.max(1, Math.round(bitmap.width * s));
  canvas.height = size?.height ?? Math.max(1, Math.round(bitmap.height * s));
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.imageSmoothingEnabled = !size;       // keep masks strictly black and white
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return canvas;
}

async function usePhoto(source, name, maskSource) {
  const mine = ++pick;
  try {
    const canvas = await toCanvas(source);
    const mask = maskSource ? await toCanvas(maskSource, canvas) : null;
    if (mine !== pick) return false;       // a newer choice was made meanwhile
    photo = { name, canvas, mask, fresh: true };
  } catch {
    if (mine === pick) say("That file could not be opened. Choose a JPG, PNG or WebP image.");
    return false;
  }
  result = null;
  $("results").hidden = true;
  updateMask(mask_text());
  drawStage();
  drawSteps();
  process();
  return true;
}

const mask_text = () => photo.mask
  ? "This test image has a mask, so the results include accuracy."
  : "Optional. If corrosion is marked in white on black, the results will include accuracy.";

function updateMask(text) {
  $("mask-note").textContent = text;
  $("truth-row").hidden = !photo.mask;
}

async function usePhotoFile(file) {
  if (!file) return;
  if (await usePhoto(file, file.name.replace(/\.[^.]+$/, ""))) {
    $("sample").value = "";
    $("credit").textContent = `Showing ${file.name}`;
  }
}

$("file").onchange = (e) => { usePhotoFile(e.target.files[0]); e.target.value = ""; };

$("mask").onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file || !photo) return;
  const target = photo;
  try {
    const mask = await toCanvas(file, target.canvas);
    if (target !== photo) return;
    photo.mask = mask;
    updateMask(`Comparing with ${file.name}`);
    process();
  } catch {
    updateMask("That mask could not be opened. Choose a PNG or JPG.");
  }
};

const stage = $("stage");
stage.ondragover = (e) => { e.preventDefault(); stage.classList.add("dropping"); };
stage.ondragleave = () => stage.classList.remove("dropping");
stage.ondrop = (e) => {
  e.preventDefault();
  stage.classList.remove("dropping");
  usePhotoFile(e.dataTransfer.files[0]);
};

// Drawing -------------------------------------------------------------------

function paint(canvas, bytes) {
  const { width, height } = result.report;
  canvas.width = width;
  canvas.height = height;
  canvas.getContext("2d").putImageData(new ImageData(new Uint8ClampedArray(bytes), width, height), 0, 0);
}

// Draw the border of a mask: a dark line outside, a bright line inside.
function outline(canvas, inside, bright) {
  const { width: w, height: h } = canvas;
  const ctx = canvas.getContext("2d");
  const image = ctx.getImageData(0, 0, w, h);
  const at = (x, y) => x >= 0 && y >= 0 && x < w && y < h && inside(y * w + x);
  const near = (x, y, d, want) => {
    for (let j = -d; j <= d; j++) for (let i = -d; i <= d; i++) if (at(x + i, y + j) === want) return true;
    return false;
  };
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const colour = at(x, y) ? near(x, y, 1, false) && bright : near(x, y, 1, true) && [10, 35, 40];
    if (colour) image.data.set(colour, (y * w + x) * 4);
  }
  ctx.putImageData(image, 0, 0);
}

function drawStage() {
  const left = $("left"), right = $("right");
  $("tag-right").textContent = STEPS[step][0];
  $("explain").textContent = STEPS[step][1];
  $("tag-right").hidden = !result || step === 0;
  if (!result) {                            // show the photo while Python works
    for (const c of [left, right]) {
      c.width = photo.canvas.width;
      c.height = photo.canvas.height;
      c.getContext("2d").drawImage(photo.canvas, 0, 0);
    }
    return;
  }
  paint(left, result.images[0]);
  paint(right, result.images[step]);
  if ($("show").checked) {
    const [before, after] = result.images.slice(5);
    outline(left, (i) => before[i] > 0, [255, 210, 31]);
    // The detector runs on the original and the final image, not in between.
    if (step === 0) outline(right, (i) => before[i] > 0, [255, 210, 31]);
    if (step === 4) outline(right, (i) => after[i] > 0, [255, 210, 31]);
  }
  if (photo.mask && $("show-truth").checked) {
    const small = document.createElement("canvas");
    small.width = left.width;
    small.height = left.height;
    const ctx = small.getContext("2d");
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(photo.mask, 0, 0, small.width, small.height);
    const d = ctx.getImageData(0, 0, small.width, small.height).data;
    const marked = (i) => Math.max(d[i * 4], d[i * 4 + 1], d[i * 4 + 2]) > 127;
    for (const c of [left, right]) outline(c, marked, [255, 255, 255]);
  }
}

function drawSteps() {
  [...$("steps").children].forEach((item, n) => {
    const button = item.firstChild;
    button.setAttribute("aria-pressed", n === step);
    button.disabled = !result;
    if (result) paint(button.firstChild, result.images[n]);
  });
}

const fixed = (digits, unit = "") => (v) => v == null ? "n/a" : v.toFixed(digits) + unit;
const percent = (v) => v == null ? "n/a" : `${(v * 100).toFixed(0)}%`;

function fill(table, head, rows) {
  const row = (cells, tag) => {
    const tr = document.createElement("tr");
    cells.forEach((text, n) => {
      const cell = document.createElement(n === 0 ? "th" : tag);
      cell.scope = tag === "th" ? "col" : "row";
      if (tag !== "th" && n) cell.removeAttribute("scope");
      cell.textContent = text;
      tr.append(cell);
    });
    return tr;
  };
  const thead = document.createElement("thead"), tbody = document.createElement("tbody");
  thead.append(row(head, "th"));
  tbody.append(...rows.map((r) => row(r, "td")));
  table.replaceChildren(thead, tbody);
}

function drawTables() {
  const { before, after } = result.report;
  const line = (label, get, show) => [label, show(get(before)), show(get(after))];
  const rows = [
    line("Suspected corrosion (% of image)", (r) => r.area_percent, fixed(2, "%")),
    line("Number of regions", (r) => r.regions.length, fixed(0)),
  ];
  if (after.score) rows.push(
    line("Highlighted area that is corrosion (precision)", (r) => r.score.precision, percent),
    line("Corrosion that was found (recall)", (r) => r.score.recall, percent),
    line("Overlap with the mask (IoU)", (r) => r.score.iou, percent),
    line("Wrongly highlighted (% of image)", (r) => r.score.false_percent, fixed(2, "%")),
  );
  rows.push(
    line("Contrast (standard deviation)", (r) => r.quality.contrast, fixed(1)),
    line("Entropy (bits)", (r) => r.quality.entropy, fixed(2)),
    line("Average red", (r) => r.quality.mean_red, fixed(0)),
    line("Average green", (r) => r.quality.mean_green, fixed(0)),
    line("Average blue", (r) => r.quality.mean_blue, fixed(0)),
  );
  fill($("compare"), ["Measurement", "Original", "Enhanced"], rows);
  $("score-note").textContent = after.score ? ""
    : "More highlighted area is not proof of better detection. Add a marked mask to measure accuracy.";

  const found = after.regions;
  $("region-summary").textContent = found.length
    ? `Found in the enhanced image, largest first${found.length > 8 ? `. Showing 8 of ${found.length}; the CSV has them all` : ""}.`
    : "Nothing rust-coloured was found in the enhanced image.";
  $("regions").hidden = !found.length;
  $("save-csv").hidden = !found.length;
  fill($("regions"), ["Region", "Area", "Centre (x, y)", "Roundness", "Texture"],
    found.slice(0, 8).map((r, n) => [
      n + 1, `${r.area_percent.toFixed(2)}%`,
      `${Math.round(r.centre_x)}, ${Math.round(r.centre_y)}`,
      r.circularity.toFixed(2), r.texture.toFixed(2),
    ]));
  $("results").hidden = false;
}

// Downloads -----------------------------------------------------------------

function save(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
$("save-image").onclick = () => {
  const canvas = document.createElement("canvas");
  paint(canvas, result.images[4]);
  canvas.toBlob((blob) => save(blob, `${photo.name}-enhanced.png`));
};
$("save-csv").onclick = () => {
  const regions = result.report.after.regions;
  const keys = Object.keys(regions[0]);
  const lines = [["region", ...keys], ...regions.map((r, n) => [n + 1, ...keys.map((k) => r[k])])];
  save(new Blob([lines.map((l) => l.join(",")).join("\n")], { type: "text/csv" }), `${photo.name}-regions.csv`);
};

// Building the page ---------------------------------------------------------

STEPS.forEach(([name], n) => {
  const item = document.createElement("li"), button = document.createElement("button");
  button.type = "button";
  button.disabled = true;
  button.append(document.createElement("canvas"), n ? `${n}. ${name}` : name);
  button.onclick = () => { step = n; drawSteps(); drawStage(); };
  item.append(button);
  $("steps").append(item);
});

let timer;
for (const [key, label, min, max, by, help] of CONTROLS) {
  const row = document.createElement("label");
  const input = Object.assign(document.createElement("input"), { type: "range", min, max, step: by, value: settings[key] });
  const value = document.createElement("output"), note = document.createElement("small");
  value.textContent = settings[key];
  note.textContent = help;
  input.oninput = () => {
    settings[key] = Number(input.value);
    value.textContent = input.value;
    clearTimeout(timer);
    timer = setTimeout(process, 150);
  };
  row.append(label, value, input, note);
  $("controls").append(row);
}
$("reset").onclick = () => {
  Object.assign(settings, DEFAULTS);
  CONTROLS.forEach(([key], n) => {
    const row = $("controls").children[n];
    row.querySelector("input").value = settings[key];
    row.querySelector("output").textContent = settings[key];
  });
  process();
};

function setSplit(value) {
  $("split").value = value;
  stage.style.setProperty("--split", `${value}%`);
}
let sweeping = 0;
$("split").oninput = (e) => { cancelAnimationFrame(sweeping); setSplit(e.target.value); };

// When a new photo is ready, the line moves across it once to show the change.
function sweep() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  cancelAnimationFrame(sweeping);
  const begin = performance.now();
  const move = (now) => {
    const t = Math.min(1, (now - begin) / 1500);
    setSplit(100 - 55 * (1 - (1 - t) ** 3));
    if (t < 1) sweeping = requestAnimationFrame(move);
  };
  sweeping = requestAnimationFrame(move);
}
$("show").onchange = $("show-truth").onchange = () => { if (photo) drawStage(); };

const samples = await fetch(`${ROOT}samples/samples.json?v=${VERSION}`).then((r) => r.json());
$("sample").append(new Option("Your own photo", "", false, false));
$("sample").options[0].hidden = true;
samples.forEach((s, n) => $("sample").append(new Option(s.title, n)));
function useSample(n) {
  const s = samples[n];
  $("credit").textContent = s.credit;
  usePhoto(`${ROOT}samples/${s.file}`, s.file.replace(/\.[^.]+$/, ""), s.mask && `${ROOT}samples/${s.mask}`);
}
$("sample").onchange = (e) => useSample(e.target.value);

// Other parts of the site link to a test image with an address such as #sample=real-pier-pile
function sampleFromAddress() {
  const name = location.hash.startsWith("#sample=") && location.hash.slice(8);
  return name ? samples.findIndex((s) => s.file.includes(`${name}.`)) : -1;
}
function openSample() {
  const n = sampleFromAddress();
  if (n < 0) return false;
  $("sample").value = n;
  useSample(n);
  $("tool").scrollIntoView();
  startPython();
  return true;
}
addEventListener("hashchange", openSample);
if (!openSample()) {
  $("sample").value = "1";                 // the same wreck as in the explanation above
  useSample(1);
}
new IntersectionObserver((entries, watcher) => {
  if (entries.some((e) => e.isIntersecting)) { startPython(); watcher.disconnect(); }
}, { rootMargin: "900px" }).observe($("tool"));
