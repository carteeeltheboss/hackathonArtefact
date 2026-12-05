"""How the agent talks: like a real bank advisor, not a form.

A reply is built from small parts, in this order:
    [greeting back]  [empathy for the incident]  [thanks + first name]
    [what I just did: identity verified, card blocked, ticket...]
    [answer to the customer's question]
    [the ONE next question]  or  [closing: next steps + "anything else?"]

All texts exist in Arabic script ("ar"), arabizi and French ("fr").
Only templates: always correct, instant, never invents anything.
"""
from __future__ import annotations

import re

from . import replies

# ---------------------------------------------------------------- detection on the customer's message
GREETING = re.compile(r"^\W*(?:salam|slm|salut|bonjour|bonsoir|hello|hi|ahlan|sba7 lkhir|sbah lkhir|msa lkhir|"
                      r"السلام|سلام|صباح الخير|مساء الخير|أهلا|اهلا)", re.I)
GREETING_ONLY = re.compile(r"^\W*(?:salam|slm|salut|bonjour|bonsoir|hello|hi|ahlan|sba7 lkhir|sbah lkhir|"
                           r"msa lkhir|السلام|سلام|صباح الخير|مساء الخير|أهلا|اهلا)"
                           r"(?:\s*(?:3alaykom|3likom|alaykoum|عليكم|labas|لاباس|cv|ça va|ca va))*\W*$", re.I)
THANKS = re.compile(r"\b(?:merci|choukran|chokran|shukran|thanks|thank you|baraka llah)\b|شكرا|الله يجازيك|بارك الله",
                    re.I)

QUESTIONS = [
    ("identity", r"identit|hawiya|هوية|الهوية|verif|vérif|confirm|t2ked|t2kd|تأكد|تحقق|wach 3r?ftini"),
    ("card", r"bloqu|blocked|tbloqat|tbloka|bloki|مبلوكية|تبلوكات|بلوكيتي|توقفات|la carte (?:est|wach)"),
    ("ticket", r"ticket|dossier|r[ée]clamation|chikaya|شكاية|ملف|numéro de suivi|ra9m dyal"),
    ("next", r"\bquand\b|combien de temps|d[ée]lai|imta|wa9tach|fo9ach|فوقاش|إمتى|امتى|chno ghadi|"
             r"شنو غادي|et maintenant|apr[èe]s|what next|ghadi tetsalo|غادي تتاصلو|rembours|ترجع|traj3o"),
    ("human", r"conseiller|humain|une personne|agent|bnadem|mostachar|مستشار|بنادم|chi wa7ed"),
]
QUESTION_RES = [(k, re.compile(p, re.I)) for k, p in QUESTIONS]


def detect_question(text: str) -> str | None:
    """Which status question the customer is asking, if any."""
    is_question = "?" in text or "؟" in text or re.match(r"\s*(?:wach|est-ce|واش|est ce|is |are |did )", text, re.I)
    for kind, rx in QUESTION_RES:
        if rx.search(text) and (is_question or kind in ("identity", "human", "next")):
            return kind
    return None


def is_greeting(text: str) -> bool:
    return bool(GREETING.search(text))


def is_greeting_only(text: str) -> bool:
    return bool(GREETING_ONLY.match(text.strip()))


def is_thanks(text: str) -> bool:
    return bool(THANKS.search(text))


def first_name(full_name: str | None) -> str:
    if not full_name:
        return ""
    w = full_name.split()[0]
    return w[:1].upper() + w[1:] if re.match(r"[a-zà-ÿ]", w) else w


# ---------------------------------------------------------------- texts
GREET_BACK = {"ar": "وعليكم السلام، مرحبا بيك.", "arabizi": "Wa 3alaykom salam, mar7ba bik.",
              "fr": "Bonjour et bienvenue."}

WELCOME = {
    "ar": "وعليكم السلام، مرحبا بيك! أنا هنا باش نعاونك إلا كان عندك شي مشكل فالكارط ولا فشي تحويل. شنو وقع ليك؟",
    "arabizi": "Wa 3alaykom salam, mar7ba bik! Ana hna bach n3awnek ila kan 3ndek chi mochkil f la carte wla f chi virement. Chno w9a3 lik?",
    "fr": "Bonjour et bienvenue ! Je suis là pour vous aider en cas de problème avec votre carte ou un virement. Que s'est-il passé ?",
}

EMPATHY = {
    "ar": {"lost_card": "ماعليش، غادي نعاونك فهاد المشكل ديال الكارط اللي ضاعت.",
           "stolen_card": "ماعليش عليك، غادي نديرو اللازم باش ما يتخصمو ليك حتى شي فلوس.",
           "card_swallowed_atm": "واخا، الجيشي حبس ليك الكارط، أنا معاك.",
           "unrecognized_transaction": "فاهمك، غادي نشوفو هاد العملية اللي ما درتيهاش.",
           "failed_transfer": "واخا، غادي نتبعو هاد التحويل اللي ما وصلش."},
    "arabizi": {"lost_card": "Ma3lich, ghadi n3awnek f had lmochkil dyal la carte li da3et.",
                "stolen_card": "Ma3lich 3lik, ghadi ndiro llazem bach ma ytkhsmo lik 7ta chi flous.",
                "card_swallowed_atm": "Wakha, l GAB 7bes lik la carte, ana m3ak.",
                "unrecognized_transaction": "Fahmek, ghadi nchoufo had l3amaliya li ma drtihach.",
                "failed_transfer": "Wakha, ghadi ntab3o had l virement li ma wslch."},
    "fr": {"lost_card": "Je suis désolé pour la perte de votre carte, nous allons régler ça ensemble.",
           "stolen_card": "Je suis désolé, un vol de carte c'est stressant. Nous allons sécuriser votre compte.",
           "card_swallowed_atm": "D'accord, le distributeur a gardé votre carte, je m'en occupe.",
           "unrecognized_transaction": "Je comprends votre inquiétude, nous allons vérifier cette opération.",
           "failed_transfer": "D'accord, je vais m'occuper de votre virement non reçu."},
}

ACK = {  # varied by turn so it does not repeat
    "ar": ["شكرا{name}.", "مزيان{name}.", "واخا{name}."],
    "arabizi": ["Choukran{name}.", "Mzyan{name}.", "Wakha{name}."],
    "fr": ["Merci{name}.", "Très bien{name}.", "Parfait{name}."],
}

DID = {
    "verified": {"ar": "تأكدت من الهوية ديالك.", "arabizi": "T2kkedt mn l hawiya dyalk.",
                 "fr": "J'ai bien vérifié votre identité."},
    "blocked": {"ar": "باش تكون فالأمان، بلوكيت الكارط اللي كتسالي ب {card}.",
                "arabizi": "Bach tkoun f l2aman, bloquit la carte li katsali b {card}.",
                "fr": "Par sécurité, j'ai bloqué votre carte se terminant par {card}."},
    "ticket": {"ar": "تسجلات الشكاية ديالك برقم {tid}.", "arabizi": "Tsjlat chikaya dyalk b ra9m {tid}.",
               "fr": "Votre déclaration est enregistrée sous le numéro {tid}."},
    "advisor": {"ar": "حيت المبلغ فوق 10.000 درهم، واحد المستشار غادي يتاصل بيك شخصيا.",
                "arabizi": "7it lmablagh fo9 10.000 dh, wa7ed l conseiller ghadi yt3ayet lik chakhsiyan.",
                "fr": "Comme le montant dépasse 10 000 DH, un conseiller va aussi vous rappeler personnellement."},
}

NEXT_STEPS = {
    "ar": {"lost_card": "تقدر تطلب كارط جديدة فأي وكالة.", "stolen_card": "تقدر تطلب كارط جديدة فأي وكالة.",
           "card_swallowed_atm": "غادي نتاصلو بيك باش تجبد الكارط من الوكالة.",
           "unrecognized_transaction": "الفريق ديالنا غادي يدرس العملية ويتاصل بيك فأقرب وقت.",
           "failed_transfer": "الفريق ديالنا غادي يتبع التحويل ويتاصل بيك فأقرب وقت."},
    "arabizi": {"lost_card": "T9der tetlob carte jdida f ay agence.", "stolen_card": "T9der tetlob carte jdida f ay agence.",
                "card_swallowed_atm": "Ghadi nt3aytou lik bach tjbed la carte mn l agence.",
                "unrecognized_transaction": "L équipe dyalna ghadi tchouf l3amaliya w tt3ayet lik f a9rab wa9t.",
                "failed_transfer": "L équipe dyalna ghadi ttab3 l virement w tt3ayet lik f a9rab wa9t."},
    "fr": {"lost_card": "Vous pourrez demander une nouvelle carte dans n'importe quelle agence.",
           "stolen_card": "Vous pourrez demander une nouvelle carte dans n'importe quelle agence.",
           "card_swallowed_atm": "Nous vous contacterons pour récupérer votre carte en agence.",
           "unrecognized_transaction": "Notre équipe va analyser l'opération et vous recontacter rapidement.",
           "failed_transfer": "Notre équipe va suivre le virement et vous recontacter rapidement."},
}

ANYTHING_ELSE = {"ar": "واش كاين شي حاجة أخرى نقدر نعاونك فيها؟",
                 "arabizi": "Wach kayn chi 7aja okhra n9der n3awnek fiha?",
                 "fr": "Puis-je vous aider pour autre chose ?"}
GOODBYE = {"ar": "العفو! الله يسهل عليك، نهارك مبروك.", "arabizi": "La choukran 3la wajib! Nharek mabrouk.",
           "fr": "Avec plaisir ! Bonne journée."}
CONTINUE = {"ar": "باش نكملو:", "arabizi": "Bach nkmlo:", "fr": "Pour continuer :"}
AGENCY = {"ar": "الوكالة ديالك تقدر تعاونك فهادشي.", "arabizi": "L agence dyalk t9der t3awnek f hadchi.",
          "fr": "Votre agence pourra vous renseigner."}
OOS_MID = {"ar": "سمح ليا، هادشي ما نقدرش نعاونك فيه هنا.", "arabizi": "Smeh liya, hadchi ma n9derch n3awnek fih hna.",
           "fr": "Désolé, je ne peux pas vous aider sur ce point ici."}

REFUSE = {
    "ar": "سمح ليا، أنا كنتكلف غير بمشاكل الكارط والتحويلات (كارط ضاعت، تسرقات، بلعها الجيشي، عملية ما عرفتيهاش، "
          "ولا تحويل ما وصلش). لباقي الطلبات، الوكالة ديالك غادي تعاونك. واش عندك شي مشكل من هادو؟",
    "arabizi": "Smeh liya, ana kantkllf ghir b mochkil dyal la carte w l virements (carte da3et, tsr9at, bl3ha l GAB, "
               "3amaliya ma 3reftihach, wla virement ma wslch). L ba9i dyal talabat, l agence dyalk t9der t3awnek. "
               "Wach 3ndek chi mochkil mn hadou?",
    "fr": "Désolé, je m'occupe uniquement des incidents de carte et de virement (carte perdue, volée, avalée par un "
          "distributeur, opération non reconnue, virement non reçu). Pour les autres demandes, votre agence pourra "
          "vous aider. Avez-vous un problème de ce type ?",
}

ODD_AMOUNT = {"ar": "المبلغ ديال {amount} درهم بان ليا قليل بزاف. عافاك تأكد ليا شحال هو المبلغ بالضبط؟",
              "arabizi": "Lmablagh dyal {amount} dh ban liya 9lil bzzaf. 3afak t2ked liya chhal howa bdebt?",
              "fr": "Le montant de {amount} DH me paraît inhabituel. Pouvez-vous me confirmer le montant exact ?"}

ANSWERS = {
    "identity_yes": {"ar": "إيه، الهوية ديالك متأكد منها.", "arabizi": "Ah, l hawiya dyalk t2kkedt mnha.",
                     "fr": "Oui, votre identité est bien vérifiée."},
    "identity_not_yet": {"ar": "باقي، خاصني شي معلومات باش نتأكد من الهوية ديالك.",
                         "arabizi": "Ba9i, khassni chi ma3loumat bach nt2ked mn l hawiya dyalk.",
                         "fr": "Pas encore : il me faut encore quelques informations pour vérifier votre identité."},
    "card_blocked": {"ar": "إيه، الكارط اللي كتسالي ب {card} مبلوكية.",
                     "arabizi": "Ah, la carte li katsali b {card} m bloquiya.",
                     "fr": "Oui, votre carte se terminant par {card} est bien bloquée."},
    "card_not_yet": {"ar": "غادي نبلوكيها غير نتأكد من الهوية ديالك ومن الكارط.",
                     "arabizi": "Ghadi nbloquiha ghir nt2ked mn l hawiya dyalk w mn la carte.",
                     "fr": "Je la bloque dès que votre identité et la carte sont vérifiées."},
    "card_no_need": {"ar": "فهاد الحالة ما خاصش نبلوكيو الكارط.", "arabizi": "F had l7ala ma khassch nbloquiw la carte.",
                     "fr": "Pour ce type d'incident, il n'est pas nécessaire de bloquer la carte."},
    "ticket_yes": {"ar": "رقم الملف ديالك هو {tid}.", "arabizi": "Ra9m dyal dossier dyalk howa {tid}.",
                   "fr": "Votre numéro de dossier est {tid}."},
    "ticket_not_yet": {"ar": "الملف غادي يتحل غير تكمل المعلومات.", "arabizi": "Dossier ghadi yt7el ghir tkml les informations.",
                       "fr": "Le dossier sera ouvert dès que j'aurai toutes les informations."},
    "next": {"ar": "مستشار غادي يدرس الملف ديالك ويتاصل بيك فالتيليفون فأقرب وقت.",
             "arabizi": "Wa7ed l conseiller ghadi ychouf dossier dyalk w yt3ayet lik f a9rab wa9t.",
             "fr": "Un conseiller traitera votre dossier et vous contactera par téléphone dans les meilleurs délais."},
    "human": {"ar": "غادي نكمل معاك التصريح دابا، ومن بعد مستشار يقدر يتاصل بيك.",
              "arabizi": "Ghadi nkml m3ak tasri7 daba, w mn b3d wa7ed l conseiller y9der yt3ayet lik.",
              "fr": "Je termine d'abord la déclaration avec vous, puis un conseiller pourra vous rappeler."},
}


# ---------------------------------------------------------------- composition
def _answer(state: dict, lang: str) -> str:
    q = state.get("question")
    decl = state.get("decl", {})
    if q == "identity":
        return ANSWERS["identity_yes" if state.get("identity_ok") else "identity_not_yet"][lang]
    if q == "card":
        if state.get("blocked_card") and state.get("card_ok"):
            return ANSWERS["card_blocked"][lang].format(card=state["blocked_card"])
        if decl.get("incident_type") in ("card_swallowed_atm", "failed_transfer"):
            return ANSWERS["card_no_need"][lang]
        return ANSWERS["card_not_yet"][lang]
    if q == "ticket":
        if state.get("ticket_id"):
            return ANSWERS["ticket_yes"][lang].format(tid=state["ticket_id"])
        return ANSWERS["ticket_not_yet"][lang]
    if q in ("next", "human"):
        return ANSWERS[q][lang]
    return ""


def _opening(state: dict, lang: str) -> list[str]:
    """Greeting back, empathy, thanks + name: only what is new this turn."""
    events = state.get("events", [])
    parts = []
    if state.get("turn") == 1 and state.get("greeted"):
        parts.append(GREET_BACK[lang])
    if "type_new" in events:
        parts.append(EMPATHY[lang][state["decl"]["incident_type"]])
    elif "info_new" in events:
        name = first_name(state["decl"].get("full_name"))
        ack = ACK[lang][state.get("turn", 0) % len(ACK[lang])]
        parts.append(ack.format(name=(" " + name) if name and "name_new" in events else ""))
    return parts


def _done_so_far(state: dict, lang: str) -> list[str]:
    events = state.get("events", [])
    parts = []
    if "verified" in events:
        parts.append(DID["verified"][lang])
    if "blocked" in events and state.get("blocked_card"):
        parts.append(DID["blocked"][lang].format(card=state["blocked_card"]))
    return parts


def _join(parts: list[str]) -> str:
    return " ".join(p for p in parts if p)


def ask_reply(state: dict, field: str, invalid: bool) -> str:
    lang = state["lang"]
    parts = _opening(state, lang) + _done_so_far(state, lang)
    if state.get("scope") == "out_of_scope":
        parts.append(OOS_MID[lang])
    answer = _answer(state, lang)
    if answer:
        parts += [answer, CONTINUE[lang]]
    if field == "amount_mad" and state.get("odd_amount") is not None and invalid:
        parts.append(ODD_AMOUNT[lang].format(amount=f"{state['odd_amount']:g}"))
    else:
        parts.append(replies.ask(field, lang, invalid=invalid))
    return _join(parts)


def recheck_reply(state: dict, problem: str) -> str:
    lang = state["lang"]
    return _join(_opening(state, lang) + [replies.RECHECK[lang][problem]])


def confirm_reply(state: dict) -> str:
    lang = state["lang"]
    events = state.get("events", [])
    decl = state["decl"]
    if "ticket" in events:                                  # the declaration was just completed
        parts = _opening(state, lang) + _done_so_far(state, lang)
        parts.append(DID["ticket"][lang].format(tid=state["ticket_id"]))
        if "advisor" in events:
            parts.append(DID["advisor"][lang])
        parts.append(NEXT_STEPS[lang][decl["incident_type"]])
        parts.append(ANYTHING_ELSE[lang])
        return _join(parts)
    # conversation continues after the ticket
    last = state["user_turns"][-1]
    answer = _answer(state, lang)
    if answer:
        return _join([answer, ANYTHING_ELSE[lang]])
    if is_thanks(last) or re.fullmatch(r"\W*(?:non|la|no|walou|safi|c'est tout|non merci|لا|صافي|والو)\W*", last, re.I):
        return GOODBYE[lang]
    if state.get("scope") in ("out_of_scope", "chitchat"):      # "vos horaires ?" after the ticket
        return _join([OOS_MID[lang], AGENCY[lang], ANYTHING_ELSE[lang]])
    return _join([ANSWERS["ticket_yes"][lang].format(tid=state["ticket_id"]), ANYTHING_ELSE[lang]])


def handoff_reply(state: dict) -> str:
    return replies.HANDOFF[state["lang"]]


def refuse_reply(state: dict) -> str:
    return REFUSE[state["lang"]]


def welcome_reply(state: dict) -> str:
    return WELCOME[state["lang"]]
