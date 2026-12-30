import { ArrowLeftRight, ChevronDown, ChevronsUp, CreditCard, MapPin, Plus, ShieldAlert, UserRound } from "lucide-react";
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
  answered: "text-mint",
  clarify: "text-ask",
  escalated: "text-hand",
};

const ICONS = { card: CreditCard, account: UserRound, dispute: ShieldAlert, transfer: ArrowLeftRight };

/** Musaid's mark: the letter meem, its first letter. */
function Mark({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" fill="none" aria-hidden className={className}>
      <defs>
        <linearGradient id="meem" x1="50" y1="8" x2="12" y2="58" gradientUnits="userSpaceOnUse">
          <stop stopColor="#fff" />
          <stop offset="0.5" stopColor="#c9d6ff" />
          <stop offset="1" stopColor="#4fb4ff" />
        </linearGradient>
      </defs>
      <path
        d="M33 27a10 10 0 1 1 10 10H20c-7 0-10 3-10 10v11"
        stroke="url(#meem)"
        strokeWidth="8.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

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
          className="min-h-11 min-w-11 cursor-pointer rounded-full px-2 font-medium text-ink hover:bg-white/10"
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
    <article className="glass overflow-hidden rounded-3xl">
      <div className="space-y-2 p-4 sm:p-5">
        <p className={`text-sm font-medium ${TONE[answer.status]}`}>{t.status[answer.status]}</p>
        <Reply text={answer.answer} />
        {answer.status === "clarify" && onCountry && (
          <div className="flex flex-wrap gap-2 pt-2">
            {(Object.keys(t.countries) as Country[]).map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => onCountry(c)}
                className="min-h-11 cursor-pointer rounded-full bg-white/10 px-5 font-medium hover:bg-mint hover:text-deep"
              >
                {t.countries[c]}
              </button>
            ))}
          </div>
        )}
      </div>
      {answer.citations.length > 0 && (
        <details className="group border-t border-line">
          <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between bg-white/5 px-4 text-sm font-medium hover:bg-white/10 sm:px-5 [&::-webkit-details-marker]:hidden">
            {t.sources(answer.citations.length)}
            <ChevronDown aria-hidden className="size-5 transition-transform group-open:rotate-180" />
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
    <>
      <div
        aria-hidden
        className={`aurora pointer-events-none fixed inset-0 ${turns.length ? "opacity-60" : ""}`}
      />
      <div className="relative mx-auto flex min-h-dvh max-w-2xl flex-col px-4">
        <header className="grid grid-cols-[3rem_1fr_3rem] items-center py-4">
          {turns.length > 0 ? (
            <button
              type="button"
              aria-label={t.newChat}
              title={t.newChat}
              disabled={pending}
              onClick={() => setTurns([])}
              className="grid size-12 cursor-pointer place-items-center rounded-full bg-white/12 hover:bg-white/20 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Plus aria-hidden className="size-5" />
            </button>
          ) : (
            <span className="grid size-12 place-items-center">
              <Mark className="mark-small size-8" />
            </span>
          )}
          <p className="text-center font-display text-2xl uppercase">{t.name}</p>
          <button
            type="button"
            lang={lang === "ar" ? "en" : "ar"}
            aria-label={t.other}
            title={t.other}
            onClick={() => setLang(lang === "ar" ? "en" : "ar")}
            className="grid size-12 cursor-pointer place-items-center rounded-full bg-white/12 font-medium hover:bg-white/20"
          >
            {lang === "ar" ? "EN" : "ع"}
          </button>
        </header>

        <main className="flex-1 pb-8">
          {turns.length === 0 ? (
            <div className="pt-1 sm:pt-14">
              <h1 className="font-display text-4xl leading-tight uppercase sm:text-6xl">{t.greeting}</h1>
              <p className="mt-1 text-soft sm:mt-2 sm:text-lg">{t.intro}</p>
              <ul className="mt-5 grid gap-2.5 sm:mt-8 sm:gap-3 sm:grid-cols-2">
                {EXAMPLES.map(({ topic, icon, question }) => {
                  const Icon = ICONS[icon];
                  return (
                    <li key={question}>
                      <button
                        type="button"
                        onClick={() => run(question)}
                        className="glass flex h-full w-full cursor-pointer items-center gap-4 rounded-2xl px-4 py-3 text-start sm:py-4 hover:brightness-130"
                      >
                        <span className="grid size-11 shrink-0 place-items-center rounded-full bg-white/8">
                          <Icon aria-hidden className="size-5" strokeWidth={1.75} />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block font-semibold">{topic[lang]}</span>
                          <bdi lang={direction(question).lang} className={`block text-soft ${lang === "ar" ? "text-right" : "text-left"}`}>
                            {question}
                          </bdi>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
              <p className="mt-4 text-sm leading-6 sm:mt-6 text-soft">{t.demo}</p>
            </div>
          ) : (
            <>
              <h1 className="sr-only">{t.greeting}</h1>
              <ol className="space-y-8" aria-live="polite">
                {turns.map((turn, i) => (
                  <li
                    key={turn.key}
                    ref={i === turns.length - 1 ? last : undefined}
                    className="scroll-mt-4 space-y-5"
                  >
                    <div className="ms-auto w-fit max-w-[85%]">
                      <p className="mb-1.5 px-4 text-end text-sm text-soft">{t.you}</p>
                      <p
                        {...direction(turn.question)}
                        className="rounded-[1.6rem] bg-mint px-5 py-3 leading-7 break-words text-deep"
                      >
                        {turn.question}
                      </p>
                    </div>
                    {turn.answer || turn.error ? (
                      <div className="grid grid-cols-[2.25rem_1fr] gap-x-2.5">
                        <p className="col-start-2 mb-1.5 text-sm text-soft">{t.name}</p>
                        <span className="col-start-1 grid size-9 place-items-center rounded-full bg-[#0b2338]">
                          <Mark className="mark-small size-5" />
                        </span>
                        <div className="min-w-0">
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
                            <div role="alert" className="glass rounded-3xl p-4 sm:p-5">
                              <p>{t.errors[turn.error]}</p>
                              <button
                                type="button"
                                onClick={() => run(turn.question, turn.key)}
                                className="mt-3 min-h-11 cursor-pointer rounded-full bg-white/10 px-5 font-medium hover:bg-mint hover:text-deep"
                              >
                                {t.retry}
                              </button>
                            </div>
                          )}
                        </div>
                      </div>
                    ) : (
                      <div className="flex flex-col items-center gap-5 py-10">
                        <Mark className="mark breathe size-24" />
                        <p className="text-soft">{t.thinking}</p>
                      </div>
                    )}
                  </li>
                ))}
              </ol>
            </>
          )}
        </main>

        <form
          onSubmit={submit}
          className="sticky bottom-0 bg-linear-to-t from-night from-75% to-transparent pt-8 pb-4"
        >
          <label className="mb-1 flex w-fit items-center gap-1.5 ps-3 text-sm text-soft">
            <MapPin aria-hidden className="size-4" />
            {t.country}
            <select
              value={country ?? ""}
              onChange={(e) => setCountry((e.target.value || null) as Country | null)}
              className="min-h-11 cursor-pointer rounded-lg bg-transparent px-1 font-medium text-ink [&>option]:bg-[#0c1a15]"
            >
              <option value="">{t.anyCountry}</option>
              {(Object.keys(t.countries) as Country[]).map((c) => (
                <option key={c} value={c}>
                  {t.countries[c]}
                </option>
              ))}
            </select>
          </label>
          <div className="flex items-end gap-3">
            <textarea
              rows={1}
              maxLength={1000}
              value={draft}
              dir={draft ? direction(draft).dir : undefined}
              aria-label={t.placeholder}
              placeholder={t.placeholder}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKey}
              className="field-sizing-content max-h-40 min-h-14 min-w-0 flex-1 resize-none rounded-[1.75rem] bg-[#18211d] px-5 py-3.5 leading-7 ring-1 ring-line placeholder:text-soft focus:ring-mint"
            />
            <button
              type="submit"
              aria-label={t.send}
              title={t.send}
              disabled={pending || draft.trim().length < 2}
              className="orb grid size-14 shrink-0 cursor-pointer place-items-center rounded-full text-deep hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <ChevronsUp aria-hidden className="size-6" />
            </button>
          </div>
        </form>
      </div>
    </>
  );
}
