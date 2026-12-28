// Movement on the page. Nothing here changes the image processing.
// Scroll effects follow the visitor's own scrolling, so nothing moves by itself
// except the light on the wreck, which stops as soon as someone uses it.

const $ = (id) => document.getElementById(id);
const clamp = (v, low = 0, high = 1) => Math.min(high, Math.max(low, v));
const calm = matchMedia("(prefers-reduced-motion: reduce)");

// Light on the wreck ---------------------------------------------------------

const wreck = $("wreck");
const lamp = { x: 0.34, y: 0.45, toX: 0.34, toY: 0.45, used: false, seen: true };

function aim(e) {
  const box = wreck.getBoundingClientRect();
  lamp.toX = (e.clientX - box.left) / box.width;
  lamp.toY = (e.clientY - box.top) / box.height;
  lamp.used = true;
}
wreck.addEventListener("pointermove", aim);
wreck.addEventListener("pointerdown", aim);
new IntersectionObserver(([e]) => { lamp.seen = e.isIntersecting; }).observe(wreck);

function shine(now) {
  if (lamp.seen) {
    if (!lamp.used && !calm.matches) {     // drift slowly over the rust until used
      lamp.toX = 0.4 + 0.24 * Math.sin(now / 2300);
      lamp.toY = 0.5 + 0.14 * Math.sin(now / 1500);
    }
    lamp.x += (lamp.toX - lamp.x) * 0.14;
    lamp.y += (lamp.toY - lamp.y) * 0.14;
    wreck.style.setProperty("--x", `${(lamp.x * 100).toFixed(2)}%`);
    wreck.style.setProperty("--y", `${(lamp.y * 100).toFixed(2)}%`);
  }
  requestAnimationFrame(shine);
}
requestAnimationFrame(shine);

$("light").onclick = (e) => {
  const on = wreck.classList.toggle("all");
  e.target.setAttribute("aria-pressed", on);
  e.target.textContent = on ? "Back to the small light" : "Light the whole wreck";
};

// Going down: how much light is left ------------------------------------------

// Absorption of pure water per metre at 650, 550 and 450 nm (Pope and Fry, 1997).
const ABSORB = [0.34, 0.0565, 0.00922];
const DEEPEST = 15;
const plate = $("plate").getContext("2d", { willReadFrequently: true });
const lines = [...document.querySelectorAll(".dive-lines p")];
const bars = [...document.querySelectorAll(".light-left > div")];
let dry = null, drawnDepth = -1;

const picture = new Image();
picture.onload = () => {
  plate.drawImage(picture, 0, 0, 640, 416);
  dry = plate.getImageData(0, 0, 640, 416);
  drawnDepth = -1;
  update();
};
picture.src = "media/rust-plate.jpg";

function sink(depth) {
  depth = Math.round(depth * 10) / 10;
  if (depth === drawnDepth) return;
  drawnDepth = depth;
  const left = ABSORB.map((a) => Math.exp(-a * depth));     // Beer-Lambert law
  $("depth").textContent = depth.toFixed(1);
  bars.forEach((bar, n) => {
    bar.style.setProperty("--left", left[n]);
    bar.querySelector("b").textContent = `${Math.round(left[n] * 100)}%`;
  });
  const line = depth < 0.8 ? 0 : depth < 6 ? 1 : depth < 11 ? 2 : 3;
  lines.forEach((p, n) => p.classList.toggle("on", n === line));
  if (!dry) return;
  const wet = new ImageData(new Uint8ClampedArray(dry.data), 640, 416);
  for (let i = 0; i < wet.data.length; i += 4) {
    wet.data[i] *= left[0];
    wet.data[i + 1] *= left[1];
    wet.data[i + 2] *= left[2];
  }
  plate.putImageData(wet, 0, 0);
}

// The steps ------------------------------------------------------------------

const frames = [...$("frames").querySelectorAll("img")];
const edge = $("frames").querySelector(".edge");
const story = [...$("steps-story").children];

function showSteps(height) {
  // On a phone the picture covers the top of the screen, so the text is read lower down.
  const phone = innerWidth < 900;
  const from = height * (phone ? 1 : 0.85), to = height * (phone ? 0.68 : 0.42);
  let current = 0, line = 1;
  story.forEach((item, n) => {
    if (!n) return;
    const p = clamp((from - item.getBoundingClientRect().top) / (from - to));
    frames[n].style.clipPath = `inset(0 ${((1 - p) * 100).toFixed(2)}% 0 0)`;
    if (p > 0.5) current = n;
    if (p > 0 && p < 1) line = p;
  });
  edge.style.transform = `translateX(${line * 100}%)`;
  edge.style.opacity = line < 1 ? 1 : 0;
  story.forEach((item, n) => item.classList.toggle("on", n === current));
  $("now").textContent = story[current].dataset.name;
}

// One scroll handler for everything -------------------------------------------

const dive = $("dive"), bar = document.querySelector(".progress"), nav = document.querySelector(".site");
let waiting = false;
function update() {
  waiting = false;
  const height = innerHeight, page = document.documentElement;
  bar.style.transform = `scaleX(${clamp(scrollY / (page.scrollHeight - height))})`;
  const box = dive.getBoundingClientRect();
  const p = clamp(-box.top / (box.height - height));
  dive.style.setProperty("--down", p.toFixed(3));
  // The first and last tenth of the scroll hold still, so both ends can be read.
  sink(DEEPEST * clamp((p - 0.1) / 0.8));
  showSteps(height);
}
const later = () => { if (!waiting) { waiting = true; requestAnimationFrame(update); } };
addEventListener("scroll", later, { passive: true });
addEventListener("resize", later);
update();

// Results --------------------------------------------------------------------

// [name, file, IoU after enhancement, note]. The numbers are those in the report.
const SCORES = [
  ["Simulated images", [
    ["Light haze", "sim-1-light-haze", 0.90, "Almost all of the drawn rust is found."],
    ["Heavy haze", "sim-2-heavy-haze", 0.65, "About a third of the drawn rust is missed."],
  ]],
  ["Real ROV photos", [
    ["USS Nevada mast", "noaa-3-nevada-mast", 0.23, "Part of the rust is found, with some sand."],
    ["USS Nevada deck", "noaa-4-nevada-deck", 0.22, "The rust streaks are found, but too much steel is outlined."],
    ["USS Nevada turret", "noaa-5-nevada-turret", 0.11, "What it outlines is mostly right, but it finds only a little."],
    ["Tanker hull", "noaa-1-tanker-hull", 0.09, "What it outlines is mostly right, but most of the hull is missed."],
    ["Tanker and seabed", "noaa-7-tanker-approach", 0.05, "A clear failure: it outlines sand instead of the wreck."],
    ["Tanker seams", "noaa-2-tanker-seams", 0.02, "Almost everything is missed."],
  ]],
];
const VIEWS = [["found", "Found by the system"], ["marked", "Marked rust"], ["original", "Original"]];
let shown = SCORES[1][1][0], view = "found";

function address(file, kind) {
  if (kind !== "original") return `media/${file}-${kind}.jpg`;
  return file.startsWith("sim") ? `../samples/${file}.png` : `../samples/real/${file}.jpg`;
}
function showProof() {
  const [name, file, score, note] = shown;
  $("proof").src = address(file, view);
  $("proof").alt = `${name}. ${VIEWS.find(([key]) => key === view)[1]}.`;
  $("proof-note").textContent = `${name}, ${Math.round(score * 100)}% overlap. ${note} ${
    file.startsWith("sim") ? "Simulated image." : "Photo: NOAA Ocean Exploration, processed."}`;
  document.querySelectorAll(".score").forEach((b) => b.setAttribute("aria-pressed", b.dataset.file === file));
  [...$("views").children].forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === view));
}
for (const [title, rows] of SCORES) {
  const heading = document.createElement("h3");
  heading.textContent = title;
  $("scores").append(heading);
  for (const row of rows) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "score";
    button.dataset.file = row[1];
    button.style.setProperty("--v", row[2]);
    button.innerHTML = "<span></span><i aria-hidden='true'></i><b></b>";
    button.firstChild.textContent = row[0];
    button.lastChild.textContent = `${Math.round(row[2] * 100)}%`;
    button.onclick = () => { shown = row; showProof(); };
    $("scores").append(button);
  }
}
for (const [key, label] of VIEWS) {
  const button = document.createElement("button");
  button.type = "button";
  button.dataset.view = key;
  button.textContent = label;
  button.onclick = () => { view = key; showProof(); };
  $("views").append(button);
}
new IntersectionObserver((entries, watcher) => {
  if (!entries[0].isIntersecting) return;
  $("scores").classList.add("grown");
  watcher.disconnect();
}, { threshold: 0.2 }).observe($("scores"));
new IntersectionObserver((entries, watcher) => {
  if (!entries[0].isIntersecting) return;
  showProof();
  watcher.disconnect();
}, { rootMargin: "600px" }).observe($("accuracy"));
