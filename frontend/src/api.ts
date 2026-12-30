export type Status = "answered" | "clarify" | "escalated";
export type Country = "SA" | "AE" | "EG";

export interface Citation {
  chunk_id: string;
  title: string;
  section: string;
  passage: string;
}

export interface Answer {
  id: string;
  status: Status;
  answer: string;
  language: "ar" | "en";
  citations: Citation[];
  latency_ms: number;
}

export type AskError = "busy" | "limit" | "failed";

export async function ask(question: string, country: Country | null): Promise<Answer> {
  let res: Response;
  try {
    res = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, country }),
      signal: AbortSignal.timeout(60_000),
    });
  } catch {
    throw "failed" satisfies AskError;
  }
  if (res.status === 429) throw "busy" satisfies AskError;
  if (res.status === 503) throw "limit" satisfies AskError;
  if (!res.ok) throw "failed" satisfies AskError;
  return res.json();
}

export async function sendFeedback(id: string, helpful: boolean): Promise<boolean> {
  try {
    const res = await fetch("/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id, helpful }),
    });
    return res.ok;
  } catch {
    return false;
  }
}
