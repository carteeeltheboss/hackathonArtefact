"""Reply templates in the customer's style. Wording taken from the training replies."""
from __future__ import annotations

import re

ASK = {
    "ar": {
        "full_name": "عافاك الاسم والنسب ديالك؟",
        "cin": "عافاك تقدر تقولي رقم البطاقة الوطنية ديالك؟",
        "phone": "عافاك تقدر تقولي رقم التيليفون ديالك؟",
        "incident_type": "عافاك شنو وقع بالضبط؟ الكارط ضاعت، تسرقات، بلعها الجيشي، عملية ما عرفتيهاش، ولا تحويل ما وصلش؟",
        "incident_date": "عافاك تقدر تقولي فوقاش وقع هادشي؟",
        "amount_mad": "عافاك تقدر تقولي شحال هو المبلغ؟",
        "card_last4": "عافاك تقدر تقولي آخر 4 أرقام ديال الكارط؟",
        "city": "واش ممكن تقولي فاينا مدينة وقع هادشي؟",
    },
    "arabizi": {
        "full_name": "3afak l ism dialk?",
        "cin": "3afak numéro dyal CIN dialek?",
        "phone": "3afak numro dyal tilifon dialek?",
        "incident_type": "3afak chnu w9a3 bdebt? l carte da3et, tsr9at, bl3ha l GAB, opération ma3reftihach, wla virement ma wslch?",
        "incident_date": "3afak fewa9ach w9a3 hadchi?",
        "amount_mad": "3afak chhal howa lmablagh?",
        "card_last4": "3afak akhir 4 ar9am dyal l bita9a?",
        "city": "3afak f ina mdina w9a3 hadchi?",
    },
    "fr": {
        "full_name": "Pouvez-vous me donner votre nom complet ?",
        "cin": "Quel est votre numéro de CIN ?",
        "phone": "Quel est votre numéro de téléphone ?",
        "incident_type": "Que s'est-il passé exactement : carte perdue, volée, avalée par le GAB, opération non reconnue ou virement non reçu ?",
        "incident_date": "Quand cela s'est-il passé ?",
        "amount_mad": "Quel est le montant ?",
        "card_last4": "Quels sont les 4 derniers chiffres de votre carte ?",
        "city": "Dans quelle ville cela s'est-il passé ?",
    },
}

INVALID_PREFIX = {
    "ar": "سمح ليا، ما فهمتش مزيان. ",
    "arabizi": "Smeh liya, ma fhemtch mzyan. ",
    "fr": "Désolé, je n'ai pas bien compris. ",
}

RECHECK = {
    "ar": {"cin": "ما لقيناش هاد المعلومات عندنا. عافاك تأكد من رقم البطاقة الوطنية والاسم ولا التيليفون.",
           "card": "هاد الكارط ما مسجلاش باسمك. عافاك تأكد من آخر 4 أرقام ديال الكارط."},
    "arabizi": {"cin": "Ma l9inach had les informations 3ndna. 3afak t2ked mn numéro dyal CIN w smiya wla tilifon.",
                "card": "Had l carte ma msejlach b smitek. 3afak t2ked mn akhir 4 ar9am dyal l carte."},
    "fr": {"cin": "Je ne retrouve pas ces informations. Pouvez-vous vérifier votre numéro de CIN et votre nom ou téléphone ?",
           "card": "Cette carte ne figure pas sur votre dossier. Pouvez-vous vérifier les 4 derniers chiffres ?"},
}

REFUSE = {
    "ar": "نقدر نعاونك غير فالتصريح بمشاكل الكارط والتحويلات البنكية.",
    "arabizi": "N9der n3awnek ghir f tasri7 dyal mashakil l carte w l virements.",
    "fr": "Je peux seulement vous aider à déclarer un incident de carte ou de virement.",
}

HANDOFF = {
    "ar": "ما قدرناش نتأكدو من المعلومات ديالك. واحد المستشار غادي يتاصل بيك قريب.",
    "arabizi": "Ma 9dernach nt2kdo mn les informations dyalk. Wa7ed l conseiller ghadi yt3ayet lik 9riban.",
    "fr": "Je n'ai pas pu vérifier vos informations. Un conseiller va vous rappeler rapidement.",
}

DONE = {
    "ar": "شكرا، تسجلات الشكاية ديالك. غادي نتاصلو بيك قريب.",
    "arabizi": "Choukran, tsjelat chikaya dyalk. ghadi ntaslo bik 9riban.",
    "fr": "Merci, votre déclaration est enregistrée. Nous vous recontacterons rapidement.",
}
BLOCKED = {
    "ar": "الكارط اللي كتسالي ب {card} تبلوكات. ",
    "arabizi": "L carte li katsali b {card} tbloquat. ",
    "fr": "Votre carte se terminant par {card} est bloquée. ",
}
TICKET = {
    "ar": " رقم الملف: {tid}.",
    "arabizi": " Numéro dyal dossier: {tid}.",
    "fr": " Numéro de dossier : {tid}.",
}
ADVISOR = {
    "ar": " المبلغ كبير، واحد المستشار غادي يتاصل بيك.",
    "arabizi": " L mablagh kbir, wa7ed l conseiller ghadi yt3ayet lik.",
    "fr": " Le montant étant élevé, un conseiller va vous rappeler.",
}

# Words used in BOTH Darija and French ("virement", "carte", "compte") prove nothing: not listed.
_FR_WORDS = re.compile(r"\b(?:je|j'ai|j'|m'a|ma|mon|mes|vous|votre|est|suis|pas|une|les|des|du|au|aux|qui|que|"
                       r"il|elle|nous|avec|pour|dans|sur|été|hier|aujourd'hui|bonjour|bonsoir|merci|svp|"
                       r"s'il|perdu|volé|volée|avalée|n'est|arrivé|reçu|depuis|le|par|était|c'était|j'étais|finissant|à|"
                       r"quel|quels|quelle|vos|sont|comment|combien|pourquoi|où|puis-je|pouvez-vous)\b", re.I)
_DARIJA_WORDS = re.compile(r"\b(?:dyal|dyali|dial|dialek|dyalk|liya|lia|lik|smiti|smiya|ana|nta|nti|chi|wach|"
                           r"wakha|bghit|kan|kont|daba|mochkil|mouchkil|machi|w|f|fl|men|mn|hna|ghadi|"
                           r"zwin|mzyan|bzaf|bzzaf|safi|khoya|khti|choukran|salam|lbare7|lyoum|had|hadi|"
                           r"hadchi|la carta|l carte|l bita9a|flous|floss|derto|drt|ndir|kifach|chno|fin|"
                           r"imta|wa9tach|rah|raha|dak|dik)\b", re.I)
_DIGIT_LETTER = re.compile(r"(?<![\d])[a-z]*[2379][a-z]+|[a-z]+[2379](?![\d])", re.I)   # 3ndi, 9bel, 7aja, w9a3


def detect_lang(text: str, previous: str | None = None) -> str:
    """Language of the reply, kept STABLE across the conversation.

    - A short message (a name, a number, a city: 3 words or fewer) keeps the previous language.
    - Arabic script -> "ar"; otherwise arabizi signals (digits used as letters, Darija words)
      against French signals (French function words). Ties keep the previous language.
    """
    words = re.findall(r"[^\W\d_]+|\w*\d\w*", text)
    letter_words = [w for w in words if re.search(r"[^\W\d_]", w)]
    if previous and len(letter_words) <= 3:
        return previous
    arabic = len(re.findall(r"[\u0600-\u06FF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if arabic and arabic >= latin * 0.5:
        return "ar"
    darija = len(_DIGIT_LETTER.findall(text)) + len(_DARIJA_WORDS.findall(text))
    french = len(_FR_WORDS.findall(text))
    if darija > french:
        return "arabizi"
    if french > darija:
        return "fr"
    return previous or ("arabizi" if latin else "ar")


FULL_NAME_AGAIN = {
    "ar": "عافاك عطيني الاسم والنسب بجوج (مثلا: هشام السقلي).",
    "arabizi": "3afak 3tini smiya w l kniya bjouj (matalan: Hicham Skalli).",
    "fr": "Pouvez-vous me donner votre prénom ET votre nom (par exemple : Hicham Skalli) ?",
}


def ask(field: str, lang: str, invalid: bool = False) -> str:
    if invalid and field == "full_name":
        return FULL_NAME_AGAIN[lang]
    return (INVALID_PREFIX[lang] if invalid else "") + ASK[lang][field]


def confirm(lang: str, blocked: str | None, ticket_id: str | None, advisor: bool) -> str:
    msg = (BLOCKED[lang].format(card=blocked) if blocked else "") + DONE[lang]
    if ticket_id:
        msg += TICKET[lang].format(tid=ticket_id)
    if advisor:
        msg += ADVISOR[lang]
    return msg
