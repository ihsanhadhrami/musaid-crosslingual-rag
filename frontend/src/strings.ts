import type { AskError, Country, Status } from "./api";

export type Lang = "ar" | "en";

interface Strings {
  tagline: string;
  intro: string;
  demo: string;
  try: string;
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
    tagline: "دعم سهلة باي",
    intro: "اسأل بالفصحى أو بلهجتك أو بالإنجليزية.",
    demo: "عرض تجريبي لشركة خيالية. الإجابات من مركز مساعدة مكتوب بالإنجليزية، ويظهر النص الأصلي مع كل إجابة. لا تكتب بيانات شخصية.",
    try: "جرّب سؤالاً",
    placeholder: "اكتب سؤالك",
    send: "إرسال",
    thinking: "أبحث في مركز المساعدة",
    country: "بلد الحساب",
    anyCountry: "غير محدد",
    countries: { SA: "السعودية", AE: "الإمارات", EG: "مصر" },
    status: { answered: "إجابة من مركز المساعدة", clarify: "نحتاج توضيحاً", escalated: "تحويل إلى موظف دعم" },
    sources: (n) => (n === 1 ? "المصدر بالإنجليزية" : `المصادر بالإنجليزية (${n})`),
    helpful: "هل أفادتك الإجابة؟",
    yes: "نعم",
    no: "لا",
    thanks: "شكراً لك",
    retry: "إعادة المحاولة",
    errors: {
      busy: "أسئلة كثيرة خلال وقت قصير. انتظر دقيقة ثم حاول مرة أخرى.",
      limit: "وصل العرض التجريبي إلى حده اليومي. جرّب غداً.",
      failed: "تعذّر الوصول إلى الخدمة. تحقق من اتصالك ثم حاول مرة أخرى.",
    },
    other: "English",
  },
  en: {
    tagline: "Sahla Pay support",
    intro: "Ask in English, Arabic or your own dialect.",
    demo: "A demo for a fictional company. Answers come from an English help center, and the source text is shown with each one. Don't enter personal data.",
    try: "Try a question",
    placeholder: "Type your question",
    send: "Send",
    thinking: "Searching the help center",
    country: "Account country",
    anyCountry: "Not set",
    countries: { SA: "Saudi Arabia", AE: "UAE", EG: "Egypt" },
    status: { answered: "Answer from the help center", clarify: "One detail needed", escalated: "Passed to a support agent" },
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
  "ضاع كرتي وأنا في الرياض، وش أسوي؟",
  "ابني عنده ١٧ سنة واحنا في مصر، ينفع يفتح حساب؟",
  "How long do I have to dispute a card payment in the UAE?",
  "كم الحد اليومي للتحويل؟",
];

export const isArabic = (text: string) => /[ء-ي]/.test(text);
