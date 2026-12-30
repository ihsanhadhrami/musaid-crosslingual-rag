import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { type Answer, type AskError, ask, type Country, sendFeedback, type Status } from "./api";
import { EXAMPLES, isArabic, type Lang, STRINGS } from "./strings";

interface Turn {
  key: number;
  question: string;
  answer?: Answer;
  error?: AskError;
}

const TONE: Record<Status, string> = {
  answered: "bg-brand-soft text-brand",
  clarify: "bg-ask-soft text-ask",
  escalated: "bg-hand-soft text-hand",
};

const direction = (text: string) =>
  isArabic(text) ? ({ dir: "rtl", lang: "ar" } as const) : ({ dir: "ltr", lang: "en" } as const);

/** App labels stay in English inside Arabic text. Isolating them keeps "A" > "B" in order. */
function Reply({ text }: { text: string }) {
  const parts = text.split(/("[^"]+"(?:\s*>\s*"[^"]+")*)/);
  return (
    <p {...direction(text)} className="whitespace-pre-line leading-7">
      {parts.map((part, i) =>
        i % 2 ? (
          <bdi key={i} dir="auto" className="font-medium">
            {part}
          </bdi>
        ) : (
          part
        ),
      )}
    </p>
  );
}

function Feedback({ id, lang }: { id: string; lang: Lang }) {
  const t = STRINGS[lang];
  const [sent, setSent] = useState(false);
  if (sent) return <p role="status">{t.thanks}</p>;
  const send = async (helpful: boolean) => setSent(await sendFeedback(id, helpful));
  return (
    <div className="flex items-center gap-1">
      <span className="me-1">{t.helpful}</span>
      {[true, false].map((v) => (
        <button
          key={String(v)}
          type="button"
          onClick={() => send(v)}
          className="min-h-11 min-w-11 cursor-pointer rounded-lg px-2 font-medium text-ink hover:bg-paper"
        >
          {v ? t.yes : t.no}
        </button>
      ))}
    </div>
  );
}

interface CardProps {
  answer: Answer;
  lang: Lang;
  onCountry?: (c: Country) => void;
}

function AnswerCard({ answer, lang, onCountry }: CardProps) {
  const t = STRINGS[lang];
  return (
    <article className="overflow-hidden rounded-2xl border border-line bg-card">
      <div className="space-y-3 p-4 sm:p-5">
        <p className={`w-fit rounded-md px-2 py-0.5 text-sm font-medium ${TONE[answer.status]}`}>
          {t.status[answer.status]}
        </p>
        <Reply text={answer.answer} />
        {answer.status === "clarify" && onCountry && (
          <div className="flex flex-wrap gap-2">
            {(Object.keys(t.countries) as Country[]).map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => onCountry(c)}
                className="min-h-11 cursor-pointer rounded-xl border border-line px-4 font-medium hover:border-brand hover:text-brand"
              >
                {t.countries[c]}
              </button>
            ))}
          </div>
        )}
      </div>
      {answer.citations.length > 0 && (
        <details className="border-t border-line">
          <summary className="flex min-h-11 cursor-pointer items-center px-4 text-sm font-medium text-brand hover:bg-brand-soft sm:px-5">
            {t.sources(answer.citations.length)}
          </summary>
          <div dir="ltr" lang="en" className="divide-y divide-line border-t border-line text-left">
            {answer.citations.map((c) => (
              <section key={c.chunk_id} className="p-4 sm:p-5">
                <h3 className="font-semibold">{c.title}</h3>
                <p className="mb-3 text-sm text-soft">
                  {c.section} · {c.chunk_id}
                </p>
                <div className="passage">
                  <Markdown remarkPlugins={[remarkGfm]}>{c.passage}</Markdown>
                </div>
              </section>
            ))}
          </div>
        </details>
      )}
      {answer.status !== "clarify" && (
        <div className="flex min-h-11 items-center border-t border-line px-4 text-sm text-soft sm:px-5">
          <Feedback id={answer.id} lang={lang} />
        </div>
      )}
    </article>
  );
}

export default function App() {
  const [lang, setLang] = useState<Lang>(navigator.language.startsWith("en") ? "en" : "ar");
  const [country, setCountry] = useState<Country | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const last = useRef<HTMLLIElement>(null);
  const nextKey = useRef(0);
  const t = STRINGS[lang];
  const pending = turns.some((x) => !x.answer && !x.error);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  useEffect(() => {
    const smooth = !matchMedia("(prefers-reduced-motion: reduce)").matches;
    last.current?.scrollIntoView({ block: "start", behavior: smooth ? "smooth" : "auto" });
  }, [turns.length, pending]);

  async function run(question: string, retryKey?: number, known = country) {
    question = question.trim();
    if (question.length < 2 || pending) return;
    const key = retryKey ?? nextKey.current++;
    setTurns((old) => [...old.filter((x) => x.key !== key), { key, question }]);
    const update = (patch: Partial<Turn>) =>
      setTurns((old) => old.map((x) => (x.key === key ? { ...x, ...patch } : x)));
    try {
      update({ answer: await ask(question, known) });
    } catch (e) {
      update({ error: typeof e === "string" ? (e as AskError) : "failed" });
    }
  }

  function submit(e?: FormEvent) {
    e?.preventDefault();
    if (pending || draft.trim().length < 2) return;
    run(draft);
    setDraft("");
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-2xl flex-col px-4">
      <header className="flex items-center justify-between gap-3 py-4">
        <h1 className="flex items-baseline gap-2">
          <span className="text-xl font-semibold text-brand">{lang === "ar" ? "مساعد" : "Musaid"}</span>
          <span className="text-sm text-soft">{t.tagline}</span>
        </h1>
        <button
          type="button"
          lang={lang === "ar" ? "en" : "ar"}
          onClick={() => setLang(lang === "ar" ? "en" : "ar")}
          className="min-h-11 cursor-pointer rounded-lg px-3 text-sm font-medium text-brand hover:bg-brand-soft"
        >
          {t.other}
        </button>
      </header>

      <main className="flex-1 pb-6">
        {turns.length === 0 ? (
          <div className="pt-8 sm:pt-16">
            <h2 className="text-2xl font-semibold text-balance sm:text-3xl">{t.intro}</h2>
            <p className="mt-3 leading-7 text-soft">{t.demo}</p>
            <h3 className="mt-8 mb-2 text-sm font-medium text-soft">{t.try}</h3>
            <ul className="divide-y divide-line rounded-2xl border border-line bg-card">
              {EXAMPLES.map((q) => (
                <li key={q} className="first:rounded-t-2xl last:rounded-b-2xl">
                  <button
                    type="button"
                    {...direction(q)}
                    onClick={() => run(q)}
                    className="min-h-12 w-full cursor-pointer px-4 py-3 text-start hover:text-brand"
                  >
                    {q}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <ol className="space-y-8" aria-live="polite">
            {turns.map((turn, i) => (
              <li
                key={turn.key}
                ref={i === turns.length - 1 ? last : undefined}
                className="scroll-mt-4 space-y-3"
              >
                <p
                  {...direction(turn.question)}
                  className="ms-auto w-fit max-w-[85%] rounded-2xl bg-brand px-4 py-2.5 leading-7 break-words text-white"
                >
                  {turn.question}
                </p>
                {turn.answer && (
                  <AnswerCard
                    answer={turn.answer}
                    lang={lang}
                    onCountry={
                      i === turns.length - 1
                        ? (c) => {
                            setCountry(c);
                            run(turn.question, turn.key, c);
                          }
                        : undefined
                    }
                  />
                )}
                {turn.error && (
                  <div role="alert" className="rounded-2xl border border-line bg-card p-4">
                    <p>{t.errors[turn.error]}</p>
                    <button
                      type="button"
                      onClick={() => run(turn.question, turn.key)}
                      className="mt-1 min-h-11 cursor-pointer font-medium text-brand underline underline-offset-4"
                    >
                      {t.retry}
                    </button>
                  </div>
                )}
                {!turn.answer && !turn.error && (
                  <p className="flex items-center gap-2 text-soft">
                    <span className="dot size-2 rounded-full bg-brand" aria-hidden />
                    {t.thinking}
                  </p>
                )}
              </li>
            ))}
          </ol>
        )}
      </main>

      <form onSubmit={submit} className="sticky bottom-0 bg-paper pt-2 pb-4">
        <div className="rounded-2xl border border-line bg-card p-2 focus-within:border-brand">
          <textarea
            rows={2}
            maxLength={1000}
            value={draft}
            dir={draft ? direction(draft).dir : undefined}
            aria-label={t.placeholder}
            placeholder={t.placeholder}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKey}
            className="block w-full resize-none bg-transparent px-2 py-1.5 leading-7 placeholder:text-soft"
          />
          <div className="flex items-center justify-between gap-2">
            <label className="flex items-center gap-1 px-2 text-sm text-soft">
              {t.country}
              <select
                value={country ?? ""}
                onChange={(e) => setCountry((e.target.value || null) as Country | null)}
                className="min-h-11 cursor-pointer rounded-lg bg-transparent px-1 font-medium text-ink"
              >
                <option value="">{t.anyCountry}</option>
                {(Object.keys(t.countries) as Country[]).map((c) => (
                  <option key={c} value={c}>
                    {t.countries[c]}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="submit"
              disabled={pending || draft.trim().length < 2}
              className="min-h-11 cursor-pointer rounded-xl bg-brand px-5 font-medium text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {t.send}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
