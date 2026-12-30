import type { AskError, Country, Status } from "./api";

export type Lang = "ar" | "en";

interface Strings {
  name: string;
  you: string;
  newChat: string;
  greeting: string;
  intro: string;
  demo: string;
  placeholder: string;
  send: string;
  thinking: string;
  country: string;
  anyCountry: string;
  countries: Record<Country, string>;
  status: Record<Status, string>;
  sources: (n: number) => string;
  helpful: string;
  yes: string;
  no: string;
  thanks: string;
  retry: string;
  errors: Record<AskError, string>;
  other: string;
}

export const STRINGS: Record<Lang, Strings> = {
  ar: {
    name: "مساعد",
    you: "أنت",
    newChat: "محادثة جديدة",
    greeting: "كيف نقدر نساعدك؟",
    intro: "اسأل عن سهلة باي بالفصحى أو بلهجتك أو بالإنجليزية.",
    demo: "عرض تجريبي لشركة خيالية. الإجابات من مركز مساعدة مكتوب بالإنجليزية، ويظهر النص الأصلي مع كل إجابة. لا تكتب بيانات شخصية.",
    placeholder: "اكتب سؤالك",
    send: "إرسال",
    thinking: "أبحث في مركز المساعدة",
    country: "بلد الحساب",
    anyCountry: "غير محدد",
    countries: { SA: "السعودية", AE: "الإمارات", EG: "مصر" },
    status: {
      answered: "إجابة من مركز المساعدة",
      clarify: "نحتاج توضيحاً",
      escalated: "تحويل إلى موظف دعم",
    },
    sources: (n) => (n === 1 ? "المصدر بالإنجليزية" : `المصادر بالإنجليزية (${n})`),
    helpful: "هل أفادتك الإجابة؟",
    yes: "نعم",
    no: "لا",
    thanks: "شكراً لك",
    retry: "إعادة المحاولة",
    errors: {
      busy: "أسئلة كثيرة خلال وقت قصير. انتظر دقيقة ثم حاول مرة أخرى.",
      limit: "وصل العرض التجريبي إلى حده اليومي. جرّب غداً.",
      failed: "تعذّر الوصول إلى الخدمة. تحقق من شبكتك ثم حاول مرة أخرى.",
    },
    other: "English",
  },
  en: {
    name: "Musaid",
    you: "You",
    newChat: "New chat",
    greeting: "How can we help?",
    intro: "Ask about Sahla Pay in English, Arabic or your own dialect.",
    demo: "A demo for a fictional company. Answers come from an English help center, and the source text is shown with each one. Don't enter personal data.",
    placeholder: "Type your question",
    send: "Send",
    thinking: "Searching the help center",
    country: "Account country",
    anyCountry: "Not set",
    countries: { SA: "Saudi Arabia", AE: "UAE", EG: "Egypt" },
    status: {
      answered: "Answer from the help center",
      clarify: "One detail needed",
      escalated: "Passed to a support agent",
    },
    sources: (n) => (n === 1 ? "Source" : `Sources (${n})`),
    helpful: "Did this help?",
    yes: "Yes",
    no: "No",
    thanks: "Thank you",
    retry: "Try again",
    errors: {
      busy: "Too many questions in a short time. Wait a minute, then try again.",
      limit: "The demo has reached its daily limit. Try again tomorrow.",
      failed: "Couldn't reach the service. Check your connection, then try again.",
    },
    other: "العربية",
  },
};

/** Gulf, Egyptian, English and an ambiguous one that should trigger a clarifying question. */
export const EXAMPLES = [
  {
    topic: { ar: "البطاقات", en: "Cards" },
    icon: "card",
    question: "بطاقتي ضايعة وأنا في الرياض، وش أسوي؟",
  },
  {
    topic: { ar: "الحساب", en: "Account" },
    icon: "account",
    question: "ابني عمره ١٧ سنة واحنا في مصر، ينفع يفتح حساب؟",
  },
  {
    topic: { ar: "الاعتراضات", en: "Disputes" },
    icon: "dispute",
    question: "How long do I have to dispute a card payment in the UAE?",
  },
  {
    topic: { ar: "التحويلات", en: "Transfers" },
    icon: "transfer",
    question: "كم الحد اليومي للتحويل؟",
  },
] as const;

export const isArabic = (text: string) => /[ء-ي]/.test(text);
