// Widoki jako funkcje: stan i akcje na wejściu, elementy strony na wyjściu.

import {
  WEEKDAYS,
  addDays,
  dateRange,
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
  weekdayName,
} from "./dates.js";
import { circle, h, hatch, icon, tick } from "./dom.js";

const PLURALS = new Intl.PluralRules("pl-PL");
const plural = (count, one, few, many) =>
  `${count} ${{ one, few }[PLURALS.select(count)] ?? many}`;
const capitalize = (text) => text[0].toUpperCase() + text.slice(1);

export const executions = (count) => plural(count, "wykonanie", "wykonania", "wykonań");
const planOf = ({ weekdays }) =>
  weekdays.length === 7 ? "codziennie" : weekdays.map((day) => WEEKDAYS[day - 1]).join(", ");

export const FILTERS = {
  all: ["Wszystkie", () => true],
  todo: ["Do zrobienia dziś", (summary) => summary.scheduled_today && !summary.done_today],
  done: ["Zrobione dziś", (summary) => summary.done_today],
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

const button = (key, content, onclick, attributes = {}) =>
  h("button", { type: "button", class: "button", "data-key": key, onclick, ...attributes }, content);

const arrow = (key, direction, label, onclick, disabled) =>
  button(key, icon(direction), onclick, { class: "button arrow", "aria-label": label, title: label, disabled });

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
      h("a", { href: `#nawyk-${habit.id}`, "data-key": `name/${habit.id}`, title: "Otwórz szczegóły" }, habit.name, icon("right")),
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

// Lewa strona: dzisiejszy dzień. Kratki stoją na marginesie, a nazwy za czerwoną linią.
const task = (state, actions) => ({ habit, done_today: done }) => {
  const fresh = state.justMarked === `${habit.id}/${state.today}`;
  return h(
    "li",
    { "data-ink": habit.ink },
    h(
      "button",
      {
        type: "button",
        class: fresh ? "task fresh" : "task",
        "data-key": `today/${habit.id}`,
        "aria-pressed": String(done),
        onclick: () => actions.toggle(habit.id, state.today, !done),
      },
      h("span", { class: "box" }, done && hatch(dayOfMonth(state.today) + habit.id)),
      h("span", { class: "task-name" }, habit.name),
    ),
  );
};

const progress = (state, planned) => {
  const done = planned.filter((summary) => summary.done_today).length;
  if (planned.length === 0) return h("p", { class: "lead" }, "Na dziś nic nie zaplanowano.");
  if (done < planned.length) return h("p", { class: "lead" }, `Zrobione ${done} z ${planned.length}`);
  return h("p", { class: state.justMarked ? "lead all-done fresh" : "lead all-done" }, tick(), "Wszystko zrobione");
};

const todayPage = (state, actions) => {
  const planned = state.summaries.filter((summary) => summary.scheduled_today).toSorted(SORTS.added[1]);
  return h(
    "div",
    { class: "page margin" },
    h(
      "h1",
      { class: "today-title", tabindex: -1 },
      capitalize(weekdayName(state.today)),
      h("span", { class: "today-date" }, ` ${fullDate(state.today)}`),
    ),
    state.summaries.length > 0
      ? progress(state, planned)
      : h("p", { class: "lead" }, "Tu pojawi się plan dnia."),
    planned.length > 0 && h("ul", { class: "tasks", "aria-label": "Plan na dziś" }, planned.map(task(state, actions))),
  );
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

const addButton = (actions, label) =>
  button("add", [icon("plus"), label], actions.add, { class: "button primary" });

const emptyPage = (actions) =>
  h(
    "section",
    { class: "page empty-page" },
    h(
      "div",
      { class: "sample", "aria-hidden": "true" },
      ["blue", "red", "green", "violet", "orange", "teal"].map((ink, index) =>
        h("span", { class: "box", "data-ink": ink, style: { "--i": index * 3 } }, hatch(index)),
      ),
      h("span", { class: "box" }),
    ),
    h("h2", {}, "Dziennik jest jeszcze pusty"),
    h("p", {}, "Dodaj nawyk i zamaluj kratkę za każdy dzień, w którym go wykonasz. Z kratek powstaną serie i statystyki."),
    addButton(actions, "Dodaj pierwszy nawyk"),
  );

const filterButton = (state, actions) => ([id, [label]]) =>
  button(`filter/${id}`, label, () => actions.filter(id), { class: "tab", "aria-pressed": String(state.filter === id) });

const sortSelect = (state, actions) =>
  h(
    "label",
    { class: "select" },
    "Kolejność",
    h(
      "select",
      { "data-key": "sort", onchange: (event) => actions.sort(event.target.value) },
      Object.entries(SORTS).map(([id, [label]]) => h("option", { value: id, selected: id === state.sort }, label)),
    ),
  );

const dateHead = (state, days) =>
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
  );

const EMPTY_FILTER = {
  todo: "Nie ma już nic do zrobienia dziś.",
  done: "Dziś nie ma jeszcze żadnego wykonania.",
};

const habitsPage = (state, actions) => {
  const days = range(addDays(state.lastDay, 1 - state.columns), state.columns);
  const visible = state.summaries.filter(FILTERS[state.filter][1]).toSorted(SORTS[state.sort][1]);
  const startsInView = state.summaries.every(({ habit }) => habit.start >= days[0]);
  return h(
    "section",
    { class: "page", "aria-labelledby": "habits-title" },
    h("div", { class: "title-bar" }, h("h2", { id: "habits-title" }, "Nawyki"), addButton(actions, "Nowy nawyk")),
    h(
      "div",
      { class: "controls" },
      h("div", { class: "tabs", role: "group", "aria-label": "Pokaż" }, Object.entries(FILTERS).map(filterButton(state, actions))),
      sortSelect(state, actions),
    ),
    h(
      "div",
      { class: "head" },
      h(
        "div",
        { class: "pager" },
        h("span", { "aria-live": "polite" }, dateRange(days[0], state.lastDay)),
        arrow("earlier", "left", "Wcześniejsze dni", () => actions.move(-7), startsInView),
        arrow("later", "right", "Późniejsze dni", () => actions.move(7), state.lastDay === state.today),
      ),
      dateHead(state, days),
      h("div", { class: "stats", "aria-hidden": "true" }, ["seria", "rekord", "razem"].map((label) => h("span", {}, label))),
    ),
    visible.length > 0
      ? h("ul", { class: state.intro ? "rows intro" : "rows", onkeydown: moveFocus }, visible.map(row(state, actions, days)))
      : h("p", { class: "nothing" }, EMPTY_FILTER[state.filter]),
  );
};

export const listView = (state, actions) => [
  todayPage(state, actions),
  state.summaries.length > 0 ? habitsPage(state, actions) : emptyPage(actions),
];

const streak = ({ streak_length: length, streak_since: since, total }) => {
  if (length === 0) {
    return h("p", { class: "lead" }, total > 0 ? "Seria przerwana. Następne wykonanie zacznie nową." : "Zamaluj pierwszą kratkę, żeby zacząć serię.");
  }
  const [count, word] = executions(length).split(" ");
  return h("p", { class: "streak" }, h("b", {}, count), h("span", {}, ` ${word}${length > 1 ? " z rzędu" : ""}, od ${fullDate(since)}`));
};

const fact = (label, ...value) => h("div", {}, h("dt", {}, label), h("dd", {}, value));

const weekPlan = ({ weekdays }) =>
  h(
    "span",
    { class: "week-plan", "aria-hidden": "true" },
    WEEKDAYS.map((name, index) => h("span", { class: weekdays.includes(index + 1) ? "on" : null }, name)),
  );

const habitPage = (summary, actions) => {
  const { habit } = summary;
  return h(
    "div",
    { class: "page margin", "data-ink": habit.ink },
    h("a", { class: "back", href: "#" }, icon("left"), "Wszystkie nawyki"),
    h("h1", { tabindex: -1, class: "habit-title" }, habit.name),
    streak(summary),
    h(
      "dl",
      { class: "facts" },
      fact("Plan", h("span", { class: "hidden" }, planOf(habit)), weekPlan(habit)),
      fact("Najdłuższa seria", String(summary.longest_streak)),
      fact("Razem", executions(summary.total)),
      fact("Od kiedy", fullDate(habit.start)),
    ),
    h(
      "div",
      { class: "actions" },
      button("edit", "Edytuj", () => actions.edit(habit)),
      button("delete", "Usuń", () => actions.remove(summary), { class: "button danger" }),
    ),
  );
};

const calendar = (state, actions, summary) => {
  const { month } = state;
  const blanks = Array.from({ length: weekday(month) - 1 }, () => h("span", { class: "cell empty" }));
  return h(
    "section",
    { class: "calendar", "aria-labelledby": "calendar-title" },
    h(
      "div",
      { class: "title-bar" },
      h("h2", { id: "calendar-title", "aria-live": "polite" }, capitalize(monthName(month))),
      h(
        "div",
        { class: "pager" },
        arrow("previous-month", "left", "Poprzedni miesiąc", () => actions.month(previousMonth(month)), month <= monthOf(summary.habit.start)),
        arrow("next-month", "right", "Następny miesiąc", () => actions.month(nextMonth(month)), month >= monthOf(state.today)),
      ),
    ),
    h("div", { class: "month", "aria-hidden": "true" }, WEEKDAYS.map((name) => h("span", { class: "date" }, name))),
    h("div", { class: "month grid" }, blanks, monthDays(month).map((day) => dayCell(state, actions, summary, day, { number: true }))),
  );
};

const weeksChart = (state, { habit }) => {
  const counts = new Map(state.weeks.map((week) => [`${week.year}-${week.week}`, week.count]));
  const shown = state.columns === 14 ? 12 : 7;
  const first = addDays(monday(state.today), -7 * (shown - 1));
  const weeks = Array.from({ length: shown }, (_, n) => addDays(first, 7 * n)).map((day) => ({
    day,
    count: counts.get(weekKey(day)) ?? 0,
    plan: day >= monday(habit.start) ? habit.weekdays.length : 0,
  }));
  return h(
    "section",
    { "aria-labelledby": "weeks-title" },
    h("h2", { id: "weeks-title" }, "Tygodnie"),
    h("p", { class: "hint" }, "Kratka to jedno wykonanie, a kontur to liczba dni w obecnym planie. Pod spodem data poniedziałku."),
    h(
      "ol",
      { class: "weeks", style: { "--top": Math.max(...weeks.map(({ count, plan }) => Math.max(count, plan))) } },
      weeks.map(({ day, count, plan }) => {
        const [, month, date] = day.split("-");
        return h(
          "li",
          {},
          h("span", { class: "hidden" }, `Tydzień od ${fullDate(day)}: ${executions(count)}`),
          h("b", { "aria-hidden": "true" }, plan > 0 && String(count)),
          h(
            "span",
            { class: "tower", style: { "--plan": plan }, "aria-hidden": "true" },
            Array.from({ length: count }, (_, n) => h("span", { class: "brick" }, hatch(n))),
          ),
          h("span", { class: "week-date", "aria-hidden": "true" }, `${date}.${month}`),
        );
      }),
    ),
  );
};

const monthsChart = (state, { habit }) => {
  const counts = new Map(state.months.map(({ year, month, count }) => [`${year}-${month}`, count]));
  const months = [];
  for (let month = monthOf(state.today); month >= monthOf(habit.start) && months.length < 12; month = previousMonth(month)) {
    months.push(month);
  }
  return h(
    "section",
    { class: "months-section", "aria-labelledby": "months-title" },
    h("h2", { id: "months-title" }, "Miesiące"),
    h("p", { class: "hint" }, "Jedna kratka to jeden dzień miesiąca."),
    h(
      "ol",
      { class: "months" },
      months.map((month) => {
        const count = counts.get(`${Number(month.slice(0, 4))}-${Number(month.slice(5, 7))}`) ?? 0;
        return h(
          "li",
          { style: { "--count": count, "--days": monthDays(month).length } },
          h("span", {}, shortMonthName(month)),
          h("span", { class: "track", "aria-hidden": "true" }, h("span", { class: "bar" })),
          h("b", {}, String(count), h("span", { class: "hidden" }, ` ${executions(count).split(" ")[1]}`)),
        );
      }),
    ),
  );
};

export const habitView = (state, actions, summary) => [
  habitPage(summary, actions),
  h(
    "div",
    { class: "page details", "data-ink": summary.habit.ink },
    calendar(state, actions, summary),
    weeksChart(state, summary),
    monthsChart(state, summary),
  ),
];

export const failureView = (message, retry) => [
  h(
    "div",
    { class: "page single" },
    h("h1", { tabindex: -1, class: "habit-title" }, "Nie udało się otworzyć dziennika"),
    h("p", { role: "alert" }, message),
    h("button", { type: "button", class: "button primary", onclick: retry }, "Spróbuj ponownie"),
  ),
];
