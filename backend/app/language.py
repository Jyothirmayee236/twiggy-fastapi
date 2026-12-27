from __future__ import annotations

import re

LANGUAGES = ("en", "hi", "hinglish")
LANGUAGE_LABELS = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}

STATUS_LABELS = {
    "en": {
        "PLACED": "placed",
        "ACCEPTED": "accepted",
        "PREPARING": "preparing",
        "OUT_FOR_DELIVERY": "out for delivery",
        "DELIVERED": "delivered",
        "CANCELLED": "cancelled",
    },
    "hi": {
        "PLACED": "प्लेस हो गया",
        "ACCEPTED": "स्वीकार हो गया",
        "PREPARING": "तैयार हो रहा है",
        "OUT_FOR_DELIVERY": "डिलीवरी के लिए निकल गया",
        "DELIVERED": "डिलीवर हो गया",
        "CANCELLED": "रद्द हो गया",
    },
    "hinglish": {
        "PLACED": "place ho gaya",
        "ACCEPTED": "accept ho gaya",
        "PREPARING": "prepare ho raha hai",
        "OUT_FOR_DELIVERY": "delivery ke liye nikal gaya",
        "DELIVERED": "deliver ho gaya",
        "CANCELLED": "cancel ho gaya",
    },
}

COPY = {
    "en": {
        "emptyRequest": "What would you like to order?",
        "somethingNice": "What kind of food do you want, and what budget should I stay under?",
        "makeItTwoEmpty": "Make what two? Your cart is empty, so tell me the dish or restaurant first.",
        "highValueAgain": "This order is above ₹2000. Reply yes again if you still want me to place it.",
        "orderFailed": lambda detail: f"I could not place the order: {detail}",
        "orderPlaced": lambda order_id, status: f"Order placed. {order_id} is {status}. I can track it for you.",
        "missingKey": "Genie needs OPENAI_API_KEY on the server before it can search and order.",
        "chatRetry": "Could not complete that chat turn. Please try again.",
        "chatFailed": "Chat failed",
        "trackingUpdate": lambda order_id, status: f"Order {order_id} is now {status_label('en', status)}.",
        "placeholder": "Try: spicy veg under 300, no peanuts",
        "voice": "Voice",
        "listening": "Listening",
        "send": "Send",
        "emptyCart": "Cart is empty. Ask Genie to add something.",
        "previewHint": "Genie will preview the cart and wait for yes before ordering.",
        "liveTracking": "Live tracking",
        "heading": "What should we order?",
    },
    "hi": {
        "emptyRequest": "आप क्या ऑर्डर करना चाहेंगे?",
        "somethingNice": "आप किस तरह का खाना चाहते हैं, और बजट कितना रखना है?",
        "makeItTwoEmpty": "क्या दो करना है? आपका कार्ट खाली है, पहले डिश या रेस्टोरेंट बताइए।",
        "highValueAgain": "यह ऑर्डर ₹2000 से ऊपर है। अगर आप अभी भी ऑर्डर करना चाहते हैं तो फिर से हाँ लिखें।",
        "orderFailed": lambda detail: f"मैं ऑर्डर नहीं कर सका: {detail}",
        "orderPlaced": lambda order_id, status: f"ऑर्डर हो गया। {order_id} अभी {status_label('hi', status)} है। मैं इसे ट्रैक कर सकता हूँ।",
        "missingKey": "सर्च और ऑर्डर के लिए सर्वर पर OPENAI_API_KEY सेट होना चाहिए।",
        "chatRetry": "यह चैट पूरा नहीं हो सका। कृपया फिर कोशिश करें।",
        "chatFailed": "चैट असफल रही",
        "trackingUpdate": lambda order_id, status: f"ऑर्डर {order_id} अब {status_label('hi', status)} है।",
        "placeholder": "जैसे: 300 के अंदर मसालेदार वेज, बिना मूंगफली",
        "voice": "आवाज़",
        "listening": "सुन रहा हूँ",
        "send": "भेजें",
        "emptyCart": "कार्ट खाली है। जीनी से कुछ जोड़ने को कहें।",
        "previewHint": "जीनी कार्ट दिखाएगा और ऑर्डर से पहले हाँ का इंतज़ार करेगा।",
        "liveTracking": "लाइव ट्रैकिंग",
        "heading": "आज क्या ऑर्डर करें?",
    },
    "hinglish": {
        "emptyRequest": "Aap kya order karna chahenge?",
        "somethingNice": "Kis tarah ka khana chahiye, aur budget kitna rakhna hai?",
        "makeItTwoEmpty": "Kya do karna hai? Cart khaali hai, pehle dish ya restaurant bataiye.",
        "highValueAgain": "Yeh order ₹2000 se upar hai. Agar aap abhi bhi order karna chahte hain to phir se yes likhein.",
        "orderFailed": lambda detail: f"Main order nahi kar saka: {detail}",
        "orderPlaced": lambda order_id, status: f"Order ho gaya. {order_id} abhi {status_label('hinglish', status)} hai. Main ise track kar sakta hoon.",
        "missingKey": "Search aur order ke liye server par OPENAI_API_KEY set hona chahiye.",
        "chatRetry": "Yeh chat complete nahi ho saki. Please phir try karein.",
        "chatFailed": "Chat fail ho gayi",
        "trackingUpdate": lambda order_id, status: f"Order {order_id} ab {status_label('hinglish', status)} hai.",
        "placeholder": "Jaise: 300 ke andar spicy veg, no peanuts",
        "voice": "Voice",
        "listening": "Sun raha hoon",
        "send": "Send",
        "emptyCart": "Cart khaali hai. Genie se kuch add karne ko kaho.",
        "previewHint": "Genie cart dikhayega aur order se pehle yes ka wait karega.",
        "liveTracking": "Live tracking",
        "heading": "Aaj kya order karein?",
    },
}

DEVANAGARI_LETTER = re.compile(r"[\u0904-\u0939\u0958-\u0961]")
HINGLISH_MARKERS = re.compile(
    r"\b(hai|hain|kya|aap|aapke|nahi|nahin|karun|karoon|diya|mein|chahiye|kripya|theek|accha|achha)\b",
    re.I,
)


def normalize_language(value: object) -> str:
    raw = str(value or "").strip().lower()
    if raw in {"hi", "hindi"}:
        return "hi"
    if raw == "hinglish":
        return "hinglish"
    return "en"


def is_chat_language(value: object) -> bool:
    return str(value) in LANGUAGES


def reply_language_instruction(language: str) -> str:
    if language == "hi":
        return "Reply only in Hindi written in Devanagari script. Every sentence must use Devanagari. Do not reply in English or Roman Hinglish."
    if language == "hinglish":
        return "Reply only in Hinglish: Hindi written in Roman/Latin script, mixed with English where natural. Do not use Devanagari. Do not reply in full English."
    return "Reply only in English. Do not switch to Hindi or Hinglish, even if the user writes in another language."


def status_label(language: str, status: str) -> str:
    key = status.replace(" ", "_").upper()
    return STATUS_LABELS.get(language, STATUS_LABELS["en"]).get(key, status.replace("_", " ").lower())


def chat_copy(language: str) -> dict:
    return COPY.get(language, COPY["en"])


def reply_matches_language(text: str, language: str) -> bool:
    trimmed = text.strip()
    if not trimmed:
        return True
    hindi_letters = len(DEVANAGARI_LETTER.findall(trimmed))
    has_hinglish = bool(HINGLISH_MARKERS.search(trimmed))
    if language == "hi":
        return hindi_letters >= 8
    if language == "hinglish":
        return hindi_letters < 8 and has_hinglish
    return hindi_letters < 8 and not has_hinglish
