const toggle = document.getElementById("nav-toggle");
const sections = document.getElementById("sections");
const compact = window.matchMedia("(max-width: 700px)");

function setExpanded(expanded) {
  sections.hidden = !expanded;
  toggle.setAttribute("aria-expanded", String(expanded));
}

function syncNavigation() {
  toggle.hidden = !compact.matches;
  setExpanded(!compact.matches);
}

toggle.addEventListener("click", () => setExpanded(sections.hidden));
compact.addEventListener("change", syncNavigation);
syncNavigation();

