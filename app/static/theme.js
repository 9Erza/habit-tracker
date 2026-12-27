// Ładowany przed treścią strony, żeby zapisany motyw nie mignął przy starcie.
(() => {
  const saved = localStorage.getItem("theme");
  const system = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  document.documentElement.dataset.theme = saved ?? system;
})();
