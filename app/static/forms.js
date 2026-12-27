// Okna: formularz nawyku i potwierdzenie usunięcia.

import { ApiError } from "./api.js";
import { WEEKDAYS } from "./dates.js";
import { h, hatch } from "./dom.js";

const INKS = {
  blue: "niebieski",
  red: "czerwony",
  green: "zielony",
  violet: "fioletowy",
  orange: "pomarańczowy",
  teal: "turkusowy",
};

const FIELD_OF = {
  BlankName: "name",
  NameTooLong: "name",
  StartInFuture: "start",
  StartAfterEntry: "start",
  NoWeekdays: "weekdays",
};

const dialog = document.getElementById("dialog");

// Jedyny błąd formatu, jaki da się wywołać formularzem, to pusta lub niepełna data.
const fieldOf = ({ code, message }) =>
  FIELD_OF[code] ?? (code === "InvalidFormat" && message.startsWith("body.start") ? "start" : "form");

const textOf = ({ code, message }) => {
  if (code !== "InvalidFormat") return message;
  return message.startsWith("body.start") ? "Podaj pełną datę." : "Serwer nie rozpoznał danych.";
};

// Po zamknięciu okna fokus wraca do przycisku, który je otworzył, także po przerysowaniu widoku.
let openerKey;
dialog.addEventListener("close", () => {
  const opener = openerKey && document.querySelector(`[data-key="${openerKey}"]`);
  (opener || document.querySelector("h1")).focus();
});

const open = (...content) => {
  openerKey = document.activeElement?.dataset.key;
  dialog.replaceChildren(...content);
  dialog.showModal();
};

const errorSlot = (name) => h("p", { id: `error-${name}`, class: "error" });

const showErrors = (form, errors) => {
  form.querySelectorAll(".error").forEach((slot) => slot.replaceChildren());
  form.querySelectorAll("[aria-invalid]").forEach((input) => input.removeAttribute("aria-invalid"));
  for (const error of errors) {
    const slot = form.querySelector(`#error-${fieldOf(error)}`);
    slot.append(h("span", {}, textOf(error)));
    form.querySelectorAll(`[name="${fieldOf(error)}"]`).forEach((input) =>
      input.setAttribute("aria-invalid", "true"),
    );
  }
  form.querySelector("[aria-invalid]")?.focus();
};

// Wysyła formularz raz, a po błędzie zostawia okno otwarte z komunikatami przy polach.
const submitOnce = (action) => async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("[type=submit]");
  if (button.disabled) return;
  button.disabled = true;
  try {
    await action(form);
    dialog.close();
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    showErrors(form, error.errors);
  } finally {
    button.disabled = false;
  }
};

const cancelButton = (attributes = {}) =>
  h("button", { type: "button", class: "button", onclick: () => dialog.close(), ...attributes }, "Anuluj");

const readHabit = (form) => {
  const data = new FormData(form);
  return {
    name: data.get("name"),
    start: data.get("start"),
    weekdays: data.getAll("weekdays").map(Number),
    ink: data.get("ink"),
  };
};

export const openHabitForm = (habit, today, save) => {
  const values = habit ?? { name: "", start: today, weekdays: [1, 2, 3, 4, 5, 6, 7], ink: "blue" };
  const weekdayBox = (label, index) =>
    h(
      "label",
      { class: "choice" },
      h("input", {
        type: "checkbox",
        name: "weekdays",
        value: index + 1,
        checked: values.weekdays.includes(index + 1),
        "aria-describedby": "error-weekdays",
      }),
      h("span", {}, label),
    );
  const inkBox = ([ink, label], index) =>
    h(
      "label",
      { class: "choice ink", "data-ink": ink, title: label },
      h("input", { type: "radio", name: "ink", value: ink, checked: values.ink === ink, "aria-label": label }),
      h("span", {}, hatch(index)),
    );

  open(
    h(
      "form",
      { novalidate: true, onsubmit: submitOnce((form) => save(readHabit(form))) },
      h("h2", { id: "dialog-title" }, habit ? "Edytuj nawyk" : "Nowy nawyk"),
      h("label", { class: "field-label", for: "name" }, "Nazwa"),
      h("input", {
        id: "name",
        name: "name",
        value: values.name,
        autocomplete: "off",
        autofocus: true,
        placeholder: "np. 20 stron książki",
        "aria-describedby": "error-name",
      }),
      errorSlot("name"),
      h(
        "fieldset",
        {},
        h("legend", { class: "field-label" }, "W które dni"),
        h("div", { class: "choices" }, WEEKDAYS.map(weekdayBox)),
        habit && h("p", { class: "hint" }, "Zmiana dni przelicza też wcześniejsze serie."),
        errorSlot("weekdays"),
      ),
      h("label", { class: "field-label", for: "start" }, "Od kiedy"),
      h("input", {
        id: "start",
        name: "start",
        type: "date",
        value: values.start,
        max: today,
        "aria-describedby": "start-hint error-start",
      }),
      h("p", { id: "start-hint", class: "hint" }, "Wcześniejsza data pozwoli uzupełnić minione dni."),
      errorSlot("start"),
      h(
        "fieldset",
        {},
        h("legend", { class: "field-label" }, "Kolor pisaka"),
        h("div", { class: "choices" }, Object.entries(INKS).map(inkBox)),
      ),
      h("div", { id: "error-form", class: "error", role: "alert" }),
      h(
        "div",
        { class: "actions" },
        h("button", { type: "submit", class: "button primary" }, habit ? "Zapisz zmiany" : "Dodaj nawyk"),
        cancelButton(),
      ),
    ),
  );
};

export const openDeleteForm = (name, history, remove) =>
  open(
    h(
      "form",
      { onsubmit: submitOnce(remove) },
      h("h2", { id: "dialog-title" }, "Usunąć nawyk?"),
      h("p", { class: "breakable" }, `„${name}” zniknie z dziennika razem z historią (${history}).`),
      h("p", {}, "Tego nie da się cofnąć."),
      h("div", { id: "error-form", class: "error", role: "alert" }),
      h(
        "div",
        { class: "actions" },
        h("button", { type: "submit", class: "button danger" }, "Usuń nawyk"),
        cancelButton({ autofocus: true }),
      ),
    ),
  );
