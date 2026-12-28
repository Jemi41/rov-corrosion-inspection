// Movement on the report page. The report is complete without this file, and
// printing always shows everything.

const clamp = (v) => Math.min(1, Math.max(0, v));
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

document.getElementById("print").onclick = () => print();

// On small screens the contents list starts closed, so the report itself comes first.
const contents = document.querySelector(".contents details");
if (matchMedia("(max-width: 62rem)").matches) contents.open = false;

// Uncover each figure, and each box of the flowchart, when it is reached.
if (!calm) {
  document.documentElement.classList.add("moving");
  const watcher = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (!e.isIntersecting) return;
    e.target.classList.add("seen");
    watcher.unobserve(e.target);
  }), { rootMargin: "0px 0px -6% 0px" });
  document.querySelectorAll(".zoom, .flow li, .flow .bypass").forEach((e) => watcher.observe(e));
}

// Show the reading position in the top line and in the contents list.
const bar = document.querySelector(".progress");
const links = [...document.querySelectorAll(".contents a")];
const heads = links.map((a) => document.getElementById(a.hash.slice(1)));
let waiting = false;
function update() {
  waiting = false;
  bar.style.transform = `scaleX(${clamp(scrollY / (document.documentElement.scrollHeight - innerHeight))})`;
  const here = heads.findLastIndex((h) => h.getBoundingClientRect().top < 130);
  links.forEach((a, n) => {
    if (a.classList.contains("here") === (n === here)) return;
    a.classList.toggle("here", n === here);
    const list = a.closest(".contents");
    if (n === here && list.scrollHeight > list.clientHeight) list.scrollTop = a.offsetTop - list.clientHeight / 2;
  });
}
addEventListener("scroll", () => { if (!waiting) { waiting = true; requestAnimationFrame(update); } }, { passive: true });
update();

// Open a figure at full size.
const viewer = document.getElementById("viewer");
document.querySelectorAll(".zoom").forEach((link) => {
  link.onclick = (e) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    const small = link.querySelector("img"), large = viewer.querySelector("img");
    large.src = link.href;
    large.alt = small.alt;
    const words = link.closest("figure").querySelector("figcaption").cloneNode(true);
    words.querySelector(".try")?.remove();
    viewer.querySelector("p").textContent = words.textContent;
    viewer.showModal();
  };
});
