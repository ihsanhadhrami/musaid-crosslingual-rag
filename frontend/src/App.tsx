import {
  ArrowLeftRight,
  ChevronDown,
  ChevronsUp,
  CreditCard,
  MapPin,
  Plus,
  ShieldAlert,
  UserRound,
} from "lucide-react";
import { type FormEvent, type KeyboardEvent, useEffect, useMemo, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { type Answer, type AskError, ask, type Citation, type Country, sendFeedback } from "./api";
import { figuresIn, markFigures } from "./evidence";
import { EXAMPLES, isArabic, type Lang, STRINGS } from "./strings";

interface Turn {
  key: number;
  question: string;
  answer?: Answer;
  error?: AskError;
}

const ICONS = {
  card: CreditCard,
  account: UserRound,
  dispute: ShieldAlert,
  transfer: ArrowLeftRight,
};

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

/** The English passages behind an answer, with the figures it used marked. */
function Sources({ answer }: { answer: Answer }) {
  const rehype = useMemo(() => [markFigures(figuresIn(answer.answer))], [answer]);
  return (
    <div dir="ltr" lang="en" className="space-y-8 text-left">
      {answer.citations.map((c: Citation) => (
        <section key={c.chunk_id}>
          <h3 className="font-semibold">{c.title}</h3>
          <p className="mb-3 text-sm text-soft">{c.section}</p>
          <div className="passage">
            <Markdown remarkPlugins={[remarkGfm]} rehypePlugins={rehype}>
              {c.passage}
            </Markdown>
          </div>
        </section>
      ))}
    </div>
  );
}

/** Wide screens: the source stays beside the conversation and opens at the marked figure. */
function EvidencePane({ turn, lang }: { turn: Turn & { answer: Answer }; lang: Lang }) {
  const body = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = body.current;
    if (!box) return;
    const mark = box.querySelector("mark");
    const top = mark ? mark.getBoundingClientRect().top - box.getBoundingClientRect().top : 0;
    // Stay at the title when the figure is already in view.
    box.scrollTop = top > box.clientHeight * 0.8 ? box.scrollTop + top - box.clientHeight / 3 : 0;
  }, [turn.answer]);
  return (
    <aside
      aria-labelledby="evidence-title"
      className="sticky top-2 hidden h-[calc(100dvh-1rem)] flex-col rounded-3xl border border-line bg-sheet lg:flex"
    >
      <div className="px-6 pt-5 pb-4">
        <h2 id="evidence-title" className="font-semibold">
          {STRINGS[lang].sources(turn.answer.citations.length)}
        </h2>
        <bdi lang={direction(turn.question).lang} className="block truncate text-sm text-soft">
          {turn.question}
        </bdi>
      </div>
      <div
        ref={body}
        tabIndex={0}
        className="min-h-0 flex-1 overflow-y-auto rounded-b-3xl px-6 pb-6"
      >
        <Sources answer={turn.answer} />
      </div>
    </aside>
  );
}

interface CardProps {
  answer: Answer;
  lang: Lang;
  shown: boolean; // its sources are the ones in the evidence pane
  onShow: () => void;
  onCountry?: (c: Country) => void;
}

function AnswerCard({ answer, lang, shown, onShow, onCountry }: CardProps) {
  const t = STRINGS[lang];
  const count = answer.citations.length;
  return (
    <article className="surface overflow-hidden rounded-3xl">
      <div className="space-y-2 p-4 sm:p-5">
        {answer.status !== "answered" && (
          <p
            className={`text-sm font-medium ${answer.status === "clarify" ? "text-ask" : "text-hand"}`}
          >
            {t.status[answer.status]}
          </p>
        )}
        <Reply text={answer.answer} />
        {answer.status === "clarify" && onCountry && (
          <div className="flex flex-wrap gap-2 pt-2">
            {(Object.keys(t.countries) as Country[]).map((c) => (
              <button key={c} type="button" onClick={() => onCountry(c)} className="chip">
                {t.countries[c]}
              </button>
            ))}
          </div>
        )}
      </div>
      {count > 0 && (
        <details className="group lg:hidden">
          <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between bg-white/6 px-4 text-sm font-medium hover:bg-white/10 sm:px-5 [&::-webkit-details-marker]:hidden">
            {t.sources(count)}
            <ChevronDown
              aria-hidden
              className="size-5 transition-transform group-open:rotate-180"
            />
          </summary>
          <div className="bg-sheet p-4 sm:p-5">
            <Sources answer={answer} />
          </div>
        </details>
      )}
      {answer.status !== "clarify" && (
        <div className="flex min-h-12 flex-wrap items-center justify-between gap-x-4 px-4 text-sm text-soft sm:px-5">
          <Feedback id={answer.id} lang={lang} />
          {count > 0 && (
            <button
              type="button"
              aria-pressed={shown}
              onClick={onShow}
              className="hidden min-h-11 cursor-pointer font-medium text-ink underline-offset-4 hover:underline aria-pressed:text-mint lg:block"
            >
              {t.sources(count)}
            </button>
          )}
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
  const [picked, setPicked] = useState<number | null>(null);
  const last = useRef<HTMLLIElement>(null);
  const nextKey = useRef(0);
  const t = STRINGS[lang];
  const pending = turns.some((x) => !x.answer && !x.error);
  const sourced = turns.filter((x): x is Turn & { answer: Answer } => !!x.answer?.citations.length);
  const evidence = sourced.find((x) => x.key === picked) ?? sourced.at(-1);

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
    setPicked(null);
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

  const Title = turns.length ? "h1" : "p";
  return (
    <>
      <div
        aria-hidden
        className={`aurora pointer-events-none fixed inset-0 ${turns.length ? "opacity-70" : ""}`}
      />
      <div
        className={`relative mx-auto ${evidence ? "max-w-2xl lg:grid lg:max-w-none lg:grid-cols-[minmax(0,1fr)_minmax(24rem,34rem)] lg:pe-2" : "max-w-2xl"}`}
      >
        <div className="mx-auto flex min-h-dvh w-full max-w-2xl flex-col px-4">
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
                <Mark className="size-8" />
              </span>
            )}
            <Title className="text-center font-display text-2xl uppercase">{t.name}</Title>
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
              <div className="pt-1 sm:pt-[12vh]">
                <h1 className="font-display text-2xl leading-tight uppercase sm:text-[2rem]">
                  {t.greeting}
                </h1>
                <p className="mt-1 text-soft">{t.intro}</p>
                <ul className="mt-5 grid gap-2.5 sm:mt-8 sm:gap-3 sm:grid-cols-2">
                  {EXAMPLES.map(({ topic, icon, question }) => {
                    const Icon = ICONS[icon];
                    return (
                      <li key={question}>
                        <button
                          type="button"
                          onClick={() => run(question)}
                          className="surface flex h-full w-full cursor-pointer items-start gap-3 rounded-3xl p-4 text-start hover:bg-white/12"
                        >
                          <Icon
                            aria-hidden
                            className="mt-0.5 size-5 shrink-0 text-soft"
                            strokeWidth={1.5}
                          />
                          <span className="min-w-0 flex-1">
                            <span className="block font-semibold">{topic[lang]}</span>
                            <bdi
                              lang={direction(question).lang}
                              className={`block text-soft ${lang === "ar" ? "text-right" : "text-left"}`}
                            >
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
                          <Mark className="size-5" />
                        </span>
                        <div className="min-w-0">
                          {turn.answer && (
                            <AnswerCard
                              answer={turn.answer}
                              lang={lang}
                              shown={turn.key === evidence?.key}
                              onShow={() => setPicked(turn.key)}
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
                            <div role="alert" className="surface rounded-3xl p-4 sm:p-5">
                              <p>{t.errors[turn.error]}</p>
                              <button
                                type="button"
                                onClick={() => run(turn.question, turn.key)}
                                className="chip mt-3"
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
            )}
          </main>

          <form onSubmit={submit} className="sticky bottom-0 bg-night pt-2 pb-4">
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
                className="grid size-14 shrink-0 cursor-pointer place-items-center rounded-full bg-mint text-deep hover:bg-mint-bright active:scale-95 disabled:cursor-not-allowed disabled:bg-[#1c3a2e] disabled:text-soft"
              >
                <ChevronsUp aria-hidden className="size-6" />
              </button>
            </div>
          </form>
        </div>
        {evidence && <EvidencePane turn={evidence} lang={lang} />}
      </div>
    </>
  );
}
