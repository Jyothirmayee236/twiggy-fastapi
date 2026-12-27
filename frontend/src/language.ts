export const LANGUAGES = ["en", "hi", "hinglish"] as const;
export type ChatLanguage = (typeof LANGUAGES)[number];

export function normalizeLanguage(value: unknown): ChatLanguage {
  const raw = String(value ?? "").trim().toLowerCase();
  if (raw === "hi" || raw === "hindi") return "hi";
  if (raw === "hinglish") return "hinglish";
  return "en";
}

export function speechLang(language: ChatLanguage): string {
  return language === "hi" ? "hi-IN" : "en-IN";
}

const STATUS_LABELS: Record<ChatLanguage, Record<string, string>> = {
  en: { PLACED: "placed", ACCEPTED: "accepted", PREPARING: "preparing", OUT_FOR_DELIVERY: "out for delivery", DELIVERED: "delivered", CANCELLED: "cancelled" },
  hi: { PLACED: "प्लेस हो गया", ACCEPTED: "स्वीकार हो गया", PREPARING: "तैयार हो रहा है", OUT_FOR_DELIVERY: "डिलीवरी के लिए निकल गया", DELIVERED: "डिलीवर हो गया", CANCELLED: "रद्द हो गया" },
  hinglish: { PLACED: "place ho gaya", ACCEPTED: "accept ho gaya", PREPARING: "prepare ho raha hai", OUT_FOR_DELIVERY: "delivery ke liye nikal gaya", DELIVERED: "deliver ho gaya", CANCELLED: "cancel ho gaya" },
};

export function statusLabel(language: ChatLanguage, status: string): string {
  const key = status.replaceAll(" ", "_").toUpperCase();
  return STATUS_LABELS[language][key] ?? status.replaceAll("_", " ").toLowerCase();
}

export function chatCopy(language: ChatLanguage) {
  if (language === "hi") {
    return {
      heading: "आज क्या ऑर्डर करें?",
      placeholder: "जैसे: 300 के अंदर मसालेदार वेज, बिना मूंगफली",
      voice: "आवाज़",
      listening: "सुन रहा हूँ",
      stop: "रोकें",
      send: "भेजें",
      emptyCart: "कार्ट खाली है। जीनी से कुछ जोड़ने को कहें।",
      previewHint: "जीनी कार्ट दिखाएगा और ऑर्डर से पहले हाँ का इंतज़ार करेगा।",
      liveTracking: "लाइव ट्रैकिंग",
      chatRetry: "यह चैट पूरा नहीं हो सका। कृपया फिर कोशिश करें।",
      chatFailed: "चैट असफल रही",
      trackingUpdate: (orderId: string, status: string) => `ऑर्डर ${orderId} अब ${statusLabel("hi", status)} है।`,
    };
  }
  if (language === "hinglish") {
    return {
      heading: "Aaj kya order karein?",
      placeholder: "Jaise: 300 ke andar spicy veg, no peanuts",
      voice: "Voice",
      listening: "Sun raha hoon",
      stop: "Stop",
      send: "Send",
      emptyCart: "Cart khaali hai. Genie se kuch add karne ko kaho.",
      previewHint: "Genie cart dikhayega aur order se pehle yes ka wait karega.",
      liveTracking: "Live tracking",
      chatRetry: "Yeh chat complete nahi ho saki. Please phir try karein.",
      chatFailed: "Chat fail ho gayi",
      trackingUpdate: (orderId: string, status: string) => `Order ${orderId} ab ${statusLabel("hinglish", status)} hai.`,
    };
  }
  return {
    heading: "What should we order?",
    placeholder: "Try: spicy veg under 300, no peanuts",
    voice: "Voice",
    listening: "Listening",
    stop: "Stop",
    send: "Send",
    emptyCart: "Cart is empty. Ask Genie to add something.",
    previewHint: "Genie will preview the cart and wait for yes before ordering.",
    liveTracking: "Live tracking",
    chatRetry: "Could not complete that chat turn. Please try again.",
    chatFailed: "Chat failed",
    trackingUpdate: (orderId: string, status: string) => `Order ${orderId} is now ${statusLabel("en", status)}.`,
  };
}
