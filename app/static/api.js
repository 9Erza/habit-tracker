// Komunikacja z serwerem. Każda porażka staje się wyjątkiem ApiError z listą { code, message }.

export class ApiError extends Error {
  constructor(errors) {
    super(errors.map((error) => error.message).join(" "));
    this.errors = errors;
  }
}

const unexpected = (status) =>
  new ApiError([
    { code: "Unexpected", message: `Serwer zwrócił nieoczekiwaną odpowiedź (${status}).` },
  ]);

const send = async (method, path, body) => {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new ApiError([
      { code: "Offline", message: "Brak połączenia z serwerem. Sprawdź, czy aplikacja działa." },
    ]);
  }
  if (response.ok) return response;
  // Awaria bazy daje odpowiedź tekstową, więc nie zakładamy poprawnego JSON.
  const content = await response.json().catch(() => null);
  throw Array.isArray(content?.errors) ? new ApiError(content.errors) : unexpected(response.status);
};

const request = async (method, path, body) => {
  const response = await send(method, path, body);
  return response.json().catch(() => {
    throw unexpected(response.status);
  });
};

// Strumienie serwera są skończone. EventSource łączyłby się po końcu ponownie, dlatego fetch.
async function* events(path) {
  const response = await send("GET", path);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    // Pętla z read(), bo Safari długo nie obsługiwało "for await" na strumieniach.
    for (let part = await reader.read(); !part.done; part = await reader.read()) {
      const lines = (buffer + part.value).split(/\r?\n/);
      buffer = lines.pop();
      for (const line of lines) {
        if (line.startsWith("data:")) yield JSON.parse(line.slice(5));
      }
    }
  } catch {
    throw new ApiError([{ code: "Interrupted", message: "Przerwano odczyt danych z serwera." }]);
  }
}

const collect = async (path) => {
  const items = [];
  for await (const item of events(path)) items.push(item);
  return items;
};

export const getToday = async () => (await request("GET", "/today")).today;
export const getSummaries = () => request("GET", "/summary");
export const getSummary = (id) => request("GET", `/habits/${id}/summary`);
export const getDays = async (id) =>
  new Set((await collect(`/habits/${id}/entries`)).map((entry) => entry.day));
export const getWeeks = (id) => collect(`/habits/${id}/weeks`);
export const getMonths = (id) => request("GET", `/habits/${id}/months`);
export const createHabit = (habit) => request("POST", "/habits", habit);
export const editHabit = (id, habit) => request("PUT", `/habits/${id}`, habit);
export const deleteHabit = (id) => request("DELETE", `/habits/${id}`);
export const markDay = (id, day) => request("POST", `/habits/${id}/entries`, { day });
export const unmarkDay = (id, day) => request("DELETE", `/habits/${id}/entries/${day}`);
