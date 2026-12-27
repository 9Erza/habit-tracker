// Budowanie elementów. Teksty zawsze stają się węzłami tekstowymi, nigdy kodem HTML.

const SVG = "http://www.w3.org/2000/svg";

const setAttribute = (element, [name, value]) => {
  if (value === undefined || value === null || value === false) return;
  if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
  else if (name === "style") for (const pair of Object.entries(value)) element.style.setProperty(...pair);
  else element.setAttribute(name, value === true ? "" : value);
};

const build = (element, attributes, children) => {
  Object.entries(attributes).forEach((pair) => setAttribute(element, pair));
  element.append(...children.flat().filter((child) => child !== null && child !== false));
  return element;
};

export const h = (tag, attributes = {}, ...children) =>
  build(document.createElement(tag), attributes, children);

const svg = (tag, attributes, ...children) =>
  build(document.createElementNS(SVG, tag), attributes, children);

const drawing = (name, viewBox, path) =>
  svg("svg", { class: name, viewBox, "aria-hidden": "true" }, svg("path", { d: path, pathLength: 1 }));

// Trzy odręczne warianty zakreskowanej kratki.
const HATCHES = [
  "M6 13 13 6 7 23 24 6 7 33 35 7 11 38 38 13 22 38 38 23 32 38 38 33",
  "M6 11 12 6 6 21 22 7 7 31 33 6 9 38 38 11 19 38 37 21 29 38 38 31",
  "M7 14 14 7 6 25 26 6 8 35 36 8 13 37 38 15 24 38 38 25 34 37 37 34",
];

export const hatch = (seed) => drawing("hatch", "0 0 44 44", HATCHES[seed % HATCHES.length]);

export const circle = () =>
  drawing("circle", "0 0 44 44", "M30 5C16 1 4 9 4 22s9 19 20 18 17-10 16-20S30 4 17 6");

// Znak czerwonym długopisem, gdy wszystko na dziś jest zrobione.
export const tick = () => drawing("tick", "0 0 44 44", "M5 25C10 28 13 33 16 39 21 25 29 13 41 4");

const ICONS = { left: "M15 5 8 12l7 7", right: "M9 5l7 7-7 7", plus: "M12 5v14M5 12h14" };
export const icon = (name) => drawing("icon", "0 0 24 24", ICONS[name]);
