// Czyste funkcje na datach w postaci tekstu RRRR-MM-DD.
// Obliczenia są w UTC, więc zmiana czasu i strefa przeglądarki nie przesuwają dni.

const DAY = 86_400_000;
const toDate = (iso) => new Date(`${iso}T00:00:00Z`);
const toIso = (date) => date.toISOString().slice(0, 10);
const formatter = (options) => new Intl.DateTimeFormat("pl-PL", { timeZone: "UTC", ...options });

const weekdayFormat = formatter({ weekday: "long" });
const rangeFormat = formatter({ day: "numeric", month: "short" });
const longFormat = formatter({ weekday: "long", day: "numeric", month: "long" });
const fullFormat = formatter({ day: "numeric", month: "long", year: "numeric" });
const monthFormat = formatter({ month: "long", year: "numeric" });
const shortMonthFormat = formatter({ month: "short", year: "numeric" });

export const WEEKDAYS = ["pn", "wt", "śr", "cz", "pt", "so", "nd"];

export const addDays = (iso, count) => toIso(new Date(toDate(iso).getTime() + count * DAY));
export const weekday = (iso) => toDate(iso).getUTCDay() || 7;
export const dayOfMonth = (iso) => toDate(iso).getUTCDate();
export const monday = (iso) => addDays(iso, 1 - weekday(iso));
export const range = (first, count) => Array.from({ length: count }, (_, n) => addDays(first, n));

export const weekdayName = (iso) => weekdayFormat.format(toDate(iso));
export const dateRange = (first, last) => rangeFormat.formatRange(toDate(first), toDate(last));
export const longDate = (iso) => longFormat.format(toDate(iso));
export const fullDate = (iso) => fullFormat.format(toDate(iso));

// Miesiąc jest zapisany jako pierwszy dzień: RRRR-MM-01.
export const monthOf = (iso) => `${iso.slice(0, 7)}-01`;
export const nextMonth = (month) => monthOf(addDays(month, 31));
export const previousMonth = (month) => monthOf(addDays(month, -1));
export const monthName = (month) => monthFormat.format(toDate(month));
export const shortMonthName = (month) => shortMonthFormat.format(toDate(month));
export const monthDays = (month) =>
  range(month, (toDate(nextMonth(month)) - toDate(month)) / DAY);

// Klucz tygodnia ISO. O roku tygodnia decyduje jego czwartek.
export const weekKey = (iso) => {
  const thursday = addDays(monday(iso), 3);
  const dayOfYear = (toDate(thursday) - toDate(`${thursday.slice(0, 4)}-01-01`)) / DAY;
  return `${Number(thursday.slice(0, 4))}-${Math.floor(dayOfYear / 7) + 1}`;
};
