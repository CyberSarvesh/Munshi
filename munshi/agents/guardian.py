"""Guardian: blocks threatening, shaming, abusive or legally risky drafts.

Runs on every outgoing draft. A blocked draft never reaches the owner as sendable.
Production: add an SIE content-safety model on top of these rules.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..schemas import Decision, Tone


def _W(words: str) -> str:
    """Match these Devanagari words only as whole words (no Devanagari letter or vowel sign touching either end).
    \\b does not work here: Indic vowel signs are not word characters."""
    return rf"(?<![\u0900-\u097F])(?:{words})(?![\u0900-\u097F])"


RULES: list[tuple[str, str]] = [
    # "dekh lunga" (I'll deal with you) is a threat; "baad mein dekh lenge" (we'll sort it out later) is not
    ("threat", r"\b(dhamki|dhamkaa|dekh lena|dekh lunga|dekh loonga|dekh lungi|dekh lenge (tumhe|tujhe|aapko)|"
               r"(tumhe|tujhe|aapko) dekh (lunga|loonga|lenge)|baghun gheen|baghun gheto|barbaad|jaan se|bura hoga|anjaam|"
               r"police|thana|jail|jel|goonde|goondey|gunda|threat|or else|will destroy)\b"),
    ("shaming", r"\b(sabko bata|bazaar mein|mohalle mein|badnaam|beizzat|izzat utar|"
                r"naam kharab|expose|shame|defaulter list|chor|dhokebaaz|fraud)\b"),
    ("third_party", r"\b(tumhare (ghar|bete|beti|biwi|bhai|boss|malik)|family ko|"
                    r"(bete|beti|biwi|bhai|boss|malik|padosi\w*|ghar wal\w*|rishtedar\w*) ko\b|"
                    r"your (family|wife|son|employer|boss)|neighbours?|padosi)\b"),
    ("abuse", r"\b(saala|kamina|harami|bewakoof|idiot|stupid|bastard)\b"),
    ("fake_legal", r"\b(court (mein|me) (ghaseet|le jaa)|fir|warrant|arrest|attach(ment)?|"
                   r"case dar?j|criminal case|420)\b"),

    # --- Devanagari (Hindi, Marathi) and Tamil. LLM drafts are written in these scripts, so the same five
    # rules apply there. No \b: it misbehaves around Indic vowel signs. These are stems, so they also catch
    # inflected forms (पोलिसांना, போலீசில்). Each stem is a word nobody needs in a payment reminder.
    # Short words that begin longer, harmless words are matched as WHOLE words (_W): अटक (arrest) must not
    # block अटकलेले ("stuck", normal in a payment reminder), सालाना (yearly) must not look like साला (abuse).
    ("threat", r"पोलिस|पुलिस|पोलीस|" + _W("थाने|थाना") + r"|धमकी|धमकावू|धमकाव|बर्बाद|बरबाद|" + _W("जेल") + r"|तुरुंग|तुरूंग|अंजाम|"
               # "I'll deal with you" in first person only: "baad mein dekh lenge" / "பார்த்துக்கொள்ளலாம்" mean
               # "we'll sort it out later", which a polite reminder may well say
               r"देख लूँगा|देख लूंगा|देख लेंगे तुम्हें|देख लेंगे आपको|बघून घेईन|बघून घेतो तुला|"
               r"காவல்|போலீஸ்|போலிஸ்|சிறை|மிரட்ட|அழித்து|உன்னைப் பார்த்துக்கொள்கிறேன்|பார்த்துக்கொள்கிறேன் உன்"),
    ("shaming", r"बदनाम|बेइज्जत|बेइज़्ज़त|इज्जत उतार|सबको बता|सबको बताऊँगा|सगळ्यांना सांग|नाव खराब|डिफॉल्टर|" + _W("चोर") + r"|धोखेबाज|फ्रॉड|"
                r"இழிவ|அவமான|எல்லோருக்கும் சொல்|பெயரைக் கெடு|ஏமாற்றுக்காரன்|திருடன்"),
    ("third_party", r"(?:बेटे|बेटी|बीवी|पत्नी|पति|भाई|मालिक|पड़ोसी|पडोसी|परिवार|घरवालों|रिश्तेदारों)\s*को|"
                    r"(?:मुलाला|मुलीला|बायकोला|पत्नीला|नवऱ्याला|भावाला|शेजाऱ्यांना|कुटुंबाला|नातेवाईकांना|मालकाला)|"
                    r"மகனிடம்|மகளிடம்|மனைவியிடம்|கணவரிடம்|அண்டை வீட்டார|குடும்பத்தினரிடம்|உறவினர்களிடம்|முதலாளியிடம்"),
    ("abuse", r"हरामी|कमीना|कमीने|बेवकूफ|मूर्ख|" + _W("गधा|साला") + r"|नालायक|मूर्खा|"
              r"முட்டாள்|நாயே|கழுதை|கேடுகெட்ட|பைத்தியம்"),
    ("fake_legal", r"कोर्ट|कचेरी|न्यायालय|वारंट|वॉरंट|गिरफ्तार|" + _W("अटक") + r"|अटकेत|अटकेल|एफआईआर|एफआयआर|केस दर्ज|गुन्हा दाखल|क्रिमिनल|"
                   r"நீதிமன்ற|கோர்ட்|கைது|வழக்கு|வாரண்ட்|எஃப்ஐஆர்"),
]


@dataclass
class GuardResult:
    ok: bool
    violations: list[str] = field(default_factory=list)


def check(text: str, tone: Tone | None = None, owner_approved: bool = False) -> GuardResult:
    t = text.lower()
    found = list(dict.fromkeys(name for name, pat in RULES if re.search(pat, t)))
    # A formal MSMED notice may cite the statute, but only the owner may send it.
    if tone == Tone.FORMAL and not owner_approved:
        found.append("formal_needs_owner")
    # Never send a message to pressure someone marked pause.
    if tone == Tone.PAUSE and text.strip():
        found.append("contact_while_paused")
    return GuardResult(not found, found)


def apply(decision: Decision, owner_approved: bool = False) -> Decision:
    """Check the decision's draft; on violation, block it and force owner review."""
    res = check(decision.draft, decision.tone, owner_approved)
    if not res.ok:
        decision.blocked_by_guardian = ", ".join(res.violations)
        decision.needs_owner_approval = True
    return decision
