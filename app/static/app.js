// Stan aplikacji, akcje i nawigacja. Reguły serii i statystyk liczy wyłącznie serwer.

import * as api from "./api.js";
import { addDays, monthOf } from "./dates.js";
import { openDeleteForm, openHabitForm } from "./forms.js";
import { SORTS, executions, failureView, habitView, listView } from "./views.js";

const view = document.getElementById("view");
const notice = document.getElementById("notice");
const noticeText = document.getElementById("notice-text");
const themeButton = document.getElementById("theme");
const wide = matchMedia("(min-width: 900px)");
const columns = () => (wide.matches ? 14 : 7);
const savedSort = localStorage.getItem("sort");

let state = {
  openId: null,
  today: null,
  lastDay: null,
  columns: columns(),
  summaries: [],
  days: new Map(),
  weeks: [],
  months: [],
  month: null,
  filter: "all",
  sort: Object.hasOwn(SORTS, savedSort) ? savedSort : "added",
  justMarked: null,
  intro: true,
};

const idFromAddress = () => Number(location.hash.match(/^#nawyk-(\d+)$/)?.[1]) || null;
const find = (id) => state.summaries.find((summary) => summary.habit.id === id);

// Rysuje widok od nowa i oddaje fokus elementowi o tym samym kluczu.
const render = (changes = {}) => {
  state = { ...state, ...changes, columns: columns() };
  const key = document.activeElement?.dataset?.key;
  const summary = find(state.openId);
  view.replaceChildren(...(summary ? habitView(state, actions, summary) : listView(state, actions)));
  document.title = summary ? `${summary.habit.name} – Habit Tracker` : "Habit Tracker";
  if (key) (view.querySelector(`[data-key="${CSS.escape(key)}"]`) ?? view.querySelector("h1")).focus();
  state = { ...state, justMarked: null, intro: false };
};

// Potwierdzenie znika samo, a komunikat o błędzie czeka na zamknięcie.
let noticeTimer;
const notify = (text, failed = false) => {
  clearTimeout(noticeTimer);
  if (!failed) noticeTimer = setTimeout(() => (notice.hidden = true), 6000);
  notice.hidden = false;
  notice.classList.toggle("failed", failed);
  noticeText.textContent = text;
};

const loadCharts = async (id) => {
  const [weeks, months] = await Promise.all([api.getWeeks(id), api.getMonths(id)]);
  return { weeks, months };
};

// Odczyty i zapisy idą po kolei, więc starsza odpowiedź nigdy nie nadpisze nowszego stanu.
let queue = Promise.resolve();
const enqueue = (task) => {
  view.setAttribute("aria-busy", "true");
  const result = queue.then(task);
  queue = result.catch(() => {});
  const last = queue;
  queue.then(() => last === queue && view.removeAttribute("aria-busy"));
  return result;
};

// Wczytuje cały stan od nowa. Zwraca informację, czy się udało.
const reload = async () => {
  try {
    const [today, summaries] = await Promise.all([api.getToday(), api.getSummaries()]);
    const ids = summaries.map((summary) => summary.habit.id);
    const wanted = idFromAddress();
    const id = ids.includes(wanted) ? wanted : null;
    const [days, charts] = await Promise.all([
      Promise.all(ids.map(async (habitId) => [habitId, await api.getDays(habitId)])),
      id ? loadCharts(id) : {},
    ]);
    const followsToday = state.lastDay === null || state.lastDay === state.today;
    render({
      openId: id,
      today,
      summaries,
      days: new Map(days),
      ...charts,
      lastDay: followsToday ? today : state.lastDay,
      month: state.month ?? monthOf(today),
    });
    if (wanted && !id) location.hash = "";
    return true;
  } catch (error) {
    if (!(error instanceof api.ApiError)) throw error;
    view.replaceChildren(...failureView(error.message, load));
    return false;
  }
};
const load = () => enqueue(reload);

const pending = new Set();
const toggle = (id, day, done) => {
  const key = `${id}/${day}`;
  if (pending.has(key)) return;
  pending.add(key);
  enqueue(() => saveDay(id, day, done)).finally(() => pending.delete(key));
};

const saveDay = async (id, day, done) => {
  try {
    await (done ? api.markDay(id, day) : api.unmarkDay(id, day));
    const [summary, charts] = await Promise.all([
      api.getSummary(id),
      state.openId === id ? loadCharts(id) : {},
    ]);
    const marked = new Set(state.days.get(id));
    if (done) marked.add(day);
    else marked.delete(day);
    render({
      ...charts,
      summaries: state.summaries.map((old) => (old.habit.id === id ? summary : old)),
      days: new Map(state.days).set(id, marked),
      justMarked: done ? `${id}/${day}` : null,
    });
    notice.hidden = true;
  } catch (error) {
    if (!(error instanceof api.ApiError)) throw error;
    // Dane mogły się zmienić w innej karcie, więc po błędzie pokazujemy stan z serwera.
    if (await reload()) notify(error.message, true);
  }
};

const actions = {
  toggle,
  filter: (filter) => render({ filter }),
  sort: (sort) => {
    localStorage.setItem("sort", sort);
    render({ sort });
  },
  move: (count) => {
    const day = addDays(state.lastDay, count);
    render({ lastDay: day < state.today ? day : state.today });
  },
  month: (month) => render({ month }),
  add: () =>
    openHabitForm(null, state.today, async (values) => {
      const habit = await api.createHabit(values);
      await load();
      notify(`Dodano nawyk „${habit.name}”.`);
    }),
  edit: (habit) =>
    openHabitForm(habit, state.today, async (values) => {
      const edited = await api.editHabit(habit.id, values);
      await load();
      notify(`Zapisano zmiany w nawyku „${edited.name}”.`);
    }),
  remove: ({ habit, total }) =>
    openDeleteForm(habit.name, executions(total), async () => {
      await api.deleteHabit(habit.id);
      // SQLite może nadać ten numer kolejnemu nawykowi, więc porzucamy cały dotychczasowy widok.
      history.replaceState(null, "", "#");
      state = { ...state, month: null, weeks: [], months: [], filter: "all" };
      await load();
      notify(`Usunięto nawyk „${habit.name}”.`);
    }),
};

const showTheme = () => {
  const dark = document.documentElement.dataset.theme === "dark";
  themeButton.textContent = dark ? "Jasny motyw" : "Ciemny motyw";
};

themeButton.addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("theme", theme);
  showTheme();
});

document.getElementById("notice-close").addEventListener("click", () => {
  notice.hidden = true;
});

window.addEventListener("hashchange", async () => {
  notice.hidden = true;
  document.getElementById("dialog").close();
  state = { ...state, month: null };
  await load();
  view.querySelector("h1")?.focus();
  scrollTo(0, 0);
});

wide.addEventListener("change", () => state.today && render());

// Po powrocie do karty odświeżamy dane: mógł minąć dzień albo zmieniła je inna karta.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") load();
});

// Strona otwarta przez północ sama przechodzi na nowy dzień.
let lastSeenDate = new Date().toDateString();
setInterval(() => {
  const date = new Date().toDateString();
  if (date !== lastSeenDate) load();
  lastSeenDate = date;
}, 60_000);

showTheme();
load();
