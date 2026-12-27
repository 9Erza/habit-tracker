// Widoki jako funkcje: stan i akcje na wejściu, elementy strony na wyjściu.

import {
  WEEKDAYS,
  addDays,
  dayOfMonth,
  fullDate,
  longDate,
  monday,
  monthDays,
  monthName,
  monthOf,
  nextMonth,
  previousMonth,
  range,
  shortMonthName,
  weekKey,
  weekday,
} from "./dates.js";
import { circle, h, hatch } from "./dom.js";

const PLURALS = new Intl.PluralRules("pl-PL");
const plural = (count, one, few, many) =>
  `${count} ${{ one, few }[PLURALS.select(count)] ?? many}`;
const capitalize = (text) => text[0].toUpperCase() + text.slice(1);

export const executions = (count) => plural(count, "wykonanie", "wykonania", "wykonań");
const times = (count) => plural(count, "raz", "razy", "razy");
const planOf = ({ weekdays }) =>
  weekdays.length === 7 ? "codziennie" : weekdays.map((day) => WEEKDAYS[day - 1]).join(", ");

export const FILTERS = {
  all: ["wszystkie", () => true],
  todo: ["do zrobienia dziś", (summary) => summary.scheduled_today && !summary.done_today],
  done: ["zrobione dziś", (summary) => summary.done_today],
};

const descending = (key) => (a, b) => b[key] - a[key];
export const SORTS = {
  added: ["kolejność dodania", (a, b) => a.habit.id - b.habit.id],
  name: ["nazwa", (a, b) => a.habit.name.localeCompare(b.habit.name, "pl")],
  streak: ["obecna seria", descending("streak_length")],
  longest: ["najdłuższa seria", descending("longest_streak")],
  total: ["liczba wykonań", descending("total")],
};

// Kratka jednego dnia, wspólna dla listy i kalendarza.
const dayCell = (state, actions, summary, day, { number = false, index = 0 } = {}) => {
  const { habit } = summary;
  if (day < habit.start || day > state.today) {
    return h("span", { class: "cell empty" }, number && h("span", { class: "number" }, String(dayOfMonth(day))));
  }
  const done = state.days.get(habit.id).has(day);
  const planned = habit.weekdays.includes(weekday(day));
  const key = `${habit.id}/${day}`;
  const classes = ["cell", !planned && "off", day === state.today && "today", state.justMarked === key && "fresh"];
  return h(
    "button",
    {
      type: "button",
      class: classes.filter(Boolean).join(" "),
      style: { "--i": index },
      "data-key": key,
      "data-day": day,
      tabindex: day === state.today || number ? 0 : -1,
      "aria-pressed": String(done),
      "aria-label": `${habit.name}, ${longDate(day)}${planned ? "" : ", poza planem"}`,
      onclick: () => actions.toggle(habit.id, day, !done),
    },
    done && hatch(dayOfMonth(day) + habit.id),
    number && h("span", { class: "number" }, String(dayOfMonth(day))),
  );
};

const stat = (label, value) =>
  h("span", { class: "stat" }, h("span", { class: "stat-label" }, `${label} `), h("b", {}, String(value)));

const row = (state, actions, days) => (summary) => {
  const { habit } = summary;
  const cells = days.map((day, index) => dayCell(state, actions, summary, day, { index }));
  // Klawisz Tab zatrzymuje się raz na wiersz, a dalej prowadzą strzałki.
  if (!cells.some((cell) => cell.tabIndex === 0)) {
    cells.findLast((cell) => cell.tagName === "BUTTON")?.setAttribute("tabindex", 0);
  }
  return h(
    "li",
    { class: "row", "data-ink": habit.ink },
    h(
      "div",
      { class: "name" },
      h("a", { href: `#nawyk-${habit.id}`, "data-key": `name/${habit.id}` }, habit.name),
      habit.weekdays.length < 7 && h("span", { class: "plan" }, planOf(habit)),
    ),
    h("div", { class: "days", role: "group", "aria-label": habit.name }, cells),
    h(
      "div",
      { class: "stats" },
      stat("seria", summary.streak_length),
      stat("rekord", summary.longest_streak),
      stat("razem", summary.total),
    ),
  );
};

const select = (label, key, options, value, onchange) =>
  h(
    "label",
    { class: "select" },
    `${label} `,
    h(
      "select",
      { "data-key": key, onchange: (event) => onchange(event.target.value) },
      Object.entries(options).map(([id, [text]]) => h("option", { value: id, selected: id === value }, text)),
    ),
  );

const todaySentence = (summaries) => {
  const planned = summaries.filter((summary) => summary.scheduled_today);
  const left = planned.filter((summary) => !summary.done_today).length;
  if (planned.length === 0) return "Na dziś nic nie zaplanowano.";
  if (left === 0) return "Wszystko na dziś zrobione.";
  return `Na dziś zostało ${left} z ${planned.length}.`;
};

const moveFocus = (event) => {
  const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 }[event.key];
  const cell = event.target.closest("button.cell");
  if (!step || !cell) return;
  event.preventDefault();
  const horizontal = event.key === "ArrowLeft" || event.key === "ArrowRight";
  const candidates = horizontal
    ? [...cell.parentElement.querySelectorAll("button.cell")]
    : [...event.currentTarget.querySelectorAll(`button.cell[data-day="${cell.dataset.day}"]`)];
  candidates[candidates.indexOf(cell) + step]?.focus();
};

const emptyList = (actions) => [
  h("p", { class: "lead" }, "Dziennik jest jeszcze pusty."),
  h("p", { class: "text" }, "Dodaj pierwszy nawyk, a potem zamaluj kratkę za każdy dzień, w którym go wykonasz."),
  h("button", { type: "button", class: "button primary", "data-key": "add", onclick: actions.add }, "Dodaj pierwszy nawyk"),
];

export const listView = (state, actions) => {
  const heading = h("h1", { tabindex: -1 }, capitalize(longDate(state.today)));
  if (state.summaries.length === 0) return [heading, ...emptyList(actions)];

  const days = range(addDays(state.lastDay, 1 - state.columns), state.columns);
  const visible = state.summaries.filter(FILTERS[state.filter][1]).toSorted(SORTS[state.sort][1]);
  return [
    heading,
    h("p", { class: "lead" }, todaySentence(state.summaries)),
    h(
      "div",
      { class: "toolbar" },
      h("button", { type: "button", class: "button primary", "data-key": "add", onclick: actions.add }, "Nowy nawyk"),
      select("Pokaż", "filter", FILTERS, state.filter, actions.filter),
      select("Według", "sort", SORTS, state.sort, actions.sort),
    ),
    h(
      "div",
      { class: "head" },
      h(
        "div",
        { class: "pager" },
        h(
          "button",
          { type: "button", class: "button", "data-key": "earlier", disabled: state.summaries.every(({ habit }) => habit.start >= days[0]), onclick: () => actions.move(-7) },
          "Wcześniej",
        ),
        h(
          "button",
          { type: "button", class: "button", "data-key": "later", disabled: state.lastDay === state.today, onclick: () => actions.move(7) },
          "Później",
        ),
      ),
      h(
        "div",
        { class: "days", "aria-hidden": "true" },
        days.map((day) =>
          h(
            "span",
            { class: day === state.today ? "date today" : "date" },
            h("span", {}, WEEKDAYS[weekday(day) - 1]),
            h("span", {}, String(dayOfMonth(day))),
            day === state.today && circle(),
          ),
        ),
      ),
      h("div", { class: "stats", "aria-hidden": "true" }, ["seria", "rekord", "razem"].map((label) => h("span", {}, label))),
    ),
    visible.length > 0
      ? h("ul", { class: state.intro ? "rows intro" : "rows", onkeydown: moveFocus }, visible.map(row(state, actions, days)))
      : h(
          "p",
          { class: "text" },
          state.filter === "todo" ? "Nie ma już nic do zrobienia dziś." : "Dziś nie ma jeszcze żadnego wykonania.",
        ),
  ];
};

const streakSentence = (summary) =>
  summary.streak_length > 0
    ? `Seria trwa: ${times(summary.streak_length)} z rzędu, od ${fullDate(summary.streak_since)}.`
    : "Seria czeka na pierwszą kratkę.";

const calendar = (state, actions, summary) => {
  const { month } = state;
  const blanks = Array.from({ length: weekday(month) - 1 }, () => h("span", { class: "cell empty" }));
  return h(
    "section",
    { class: "calendar", "aria-labelledby": "calendar-title" },
    h("h2", { id: "calendar-title", "aria-live": "polite" }, capitalize(monthName(month))),
    h(
      "div",
      { class: "pager" },
      h(
        "button",
        { type: "button", class: "button", "data-key": "previous-month", disabled: month <= monthOf(summary.habit.start), onclick: () => actions.month(previousMonth(month)) },
        "Poprzedni",
      ),
      h(
        "button",
        { type: "button", class: "button", "data-key": "next-month", disabled: month >= monthOf(state.today), onclick: () => actions.month(nextMonth(month)) },
        "Następny",
      ),
    ),
    h("div", { class: "month", "aria-hidden": "true" }, WEEKDAYS.map((name) => h("span", { class: "date" }, name))),
    h("div", { class: "month" }, blanks, monthDays(month).map((day) => dayCell(state, actions, summary, day, { number: true }))),
  );
};

const weeksChart = (state) => {
  const counts = new Map(state.weeks.map((week) => [`${week.year}-${week.week}`, week.count]));
  const shown = state.columns === 14 ? 12 : 7;
  const first = addDays(monday(state.today), -7 * (shown - 1));
  const mondays = Array.from({ length: shown }, (_, n) => addDays(first, 7 * n));
  return h(
    "section",
    { "aria-labelledby": "weeks-title" },
    h("h2", { id: "weeks-title" }, "Tygodnie"),
    h("p", { class: "hint" }, "Jedna kratka to jedno wykonanie. Pod spodem data poniedziałku."),
    h(
      "ol",
      { class: "weeks" },
      mondays.map((day) => {
        const count = counts.get(weekKey(day)) ?? 0;
        const [, month, date] = day.split("-");
        return h(
          "li",
          {},
          h("span", { class: "hidden" }, `Tydzień od ${fullDate(day)}: ${executions(count)}`),
          h("span", { class: "tower", "aria-hidden": "true" }, Array.from({ length: count }, (_, n) => h("span", { class: "brick" }, hatch(n)))),
          h("span", { class: "week-date", "aria-hidden": "true" }, `${date}.${month}`),
        );
      }),
    ),
  );
};

const monthsChart = (state, summary) => {
  const counts = new Map(state.months.map(({ year, month, count }) => [`${year}-${month}`, count]));
  const months = [];
  for (let month = monthOf(state.today); month >= monthOf(summary.habit.start) && months.length < 12; month = previousMonth(month)) {
    months.push(month);
  }
  return h(
    "section",
    { "aria-labelledby": "months-title" },
    h("h2", { id: "months-title" }, "Miesiące"),
    h(
      "ol",
      { class: "months" },
      months.map((month) => {
        const count = counts.get(`${Number(month.slice(0, 4))}-${Number(month.slice(5, 7))}`) ?? 0;
        return h(
          "li",
          {},
          h("span", {}, shortMonthName(month)),
          h("span", { class: "bar", style: { "--count": count }, "aria-hidden": "true" }),
          h("b", {}, String(count), h("span", { class: "hidden" }, ` ${executions(count).split(" ")[1]}`)),
        );
      }),
    ),
  );
};

export const habitView = (state, actions, summary) => {
  const { habit } = summary;
  return [
    h("p", { class: "back" }, h("a", { href: "#" }, "Wszystkie nawyki")),
    h("h1", { tabindex: -1, class: "breakable" }, habit.name),
    h("p", { class: "lead" }, streakSentence(summary)),
    h(
      "p",
      { class: "text" },
      `Plan: ${planOf(habit)}, od ${fullDate(habit.start)}. Najdłuższa seria: ${summary.longest_streak}. Razem: ${executions(summary.total)}.`,
    ),
    h(
      "div",
      { class: "toolbar" },
      h("button", { type: "button", class: "button", "data-key": "edit", onclick: () => actions.edit(habit) }, "Edytuj"),
      h("button", { type: "button", class: "button danger", "data-key": "delete", onclick: () => actions.remove(summary) }, "Usuń"),
    ),
    h(
      "div",
      { class: "details", "data-ink": habit.ink },
      calendar(state, actions, summary),
      h("div", { class: "charts" }, weeksChart(state), monthsChart(state, summary)),
    ),
  ];
};

export const failureView = (message, retry) => [
  h("h1", { tabindex: -1 }, "Nie udało się otworzyć dziennika"),
  h("p", { class: "text", role: "alert" }, message),
  h("button", { type: "button", class: "button primary", onclick: retry }, "Spróbuj ponownie"),
];
