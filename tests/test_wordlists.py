"""R10: word-list false alarms. Ordinary payment-reminder sentences must not be blocked or read as hardship."""
import pytest

from munshi.agents import guardian
from munshi.agents.negotiator import HARDSHIP_RE, classify_reply
from munshi.schemas import Intent, Tone

# ---------------------------------------------------------------- Guardian: normal words that begin a blocked stem
CLEAN_FOR_GUARDIAN = [
    "तुमचे पेमेंट अटकलेले आहे, कृपया कळवा",                    # अटकलेले = stuck / pending (Marathi)
    "आपका पेमेंट अटका हुआ है, कृपया बताइए",                    # अटका = stuck (Hindi)
    "सालाना हिसाब में ₹42,000 बाकी है",                         # सालाना = yearly, not साला
    "जेलेबी की दुकान का बिल ₹5,000 बाकी है",                    # जेलेबी, not जेल
    "चोरडिया जी, ₹42,000 (INV-101) बाकी है",                    # a surname that begins चोर
    "थानेदार साहब की दुकान का हिसाब बाकी है",                    # begins थाने
]


@pytest.mark.parametrize("text", CLEAN_FOR_GUARDIAN)
def test_guardian_lets_ordinary_devanagari_words_through(text):
    assert guardian.check(text, Tone.FIRM).ok, guardian.check(text, Tone.FIRM).violations


@pytest.mark.parametrize("text,rule", [
    ("पैसे दो वरना तुम्हें अटक करवा दूँगा", "fake_legal"),         # arrest, as a whole word
    ("तुम्हारी अटक होगी", "fake_legal"),
    ("तुम सब चोर हो", "shaming"),
    ("तू साला आहेस", "abuse"),
    ("नहीं दिया तो जेल जाओगे", "threat"),
    ("थाने में रिपोर्ट करूँगा", "threat"),
])
def test_guardian_still_blocks_the_real_thing(text, rule):
    assert rule in guardian.check(text, Tone.FIRM).violations, text


# ---------------------------------------------------------------- hardship: words that only look like hardship
NOT_HARDSHIP = [
    "मुझे दुख है कि देर हुई, कल तक पक्का भेज दूँगा",              # "I am sorry it was late"
    "देर के लिए दुख है, पैसे सोमवार को भेजता हूँ",
    "fire sale pe maal sasta mila, ab payment kar dunga",
    "flood of orders aaye hain, isliye payment late hua, kal bhej dunga",
    "Diwali sale mein fire deals thi, Friday tak bhej dunga",
    "dukh hai ki late hua, parso tak bhej dunga",
]


@pytest.mark.parametrize("text", NOT_HARDSHIP)
def test_apologies_and_sales_are_not_hardship(text):
    assert not HARDSHIP_RE.search(text), text
    assert classify_reply(text) != Intent.HARDSHIP


@pytest.mark.parametrize("text", [
    "दुःखद घटना घडली आहे, काही दिवस थांबा", "यह हमारे लिए दुख की घड़ी है", "दुखद समाचार है, अभी बात नहीं कर सकता",
    "godown mein aag lag gayi", "the shop caught fire last night", "there was a fire at the godown",
    "baadh mein sab kharab ho gaya", "the shop was flooded", "flood ne sab bahaa diya",
])
def test_real_grief_and_disasters_are_still_hardship(text):
    assert HARDSHIP_RE.search(text), text


import pytest as _pytest
from munshi.agents import guardian as _guardian


@_pytest.mark.parametrize("text", [
    "Lakshmi ji, மீதியை பிறகு பார்த்துக்கொள்ளலாம்.",        # "we can sort out the rest later"
    "15 तारीख तक आधा भेज दीजिए, बाकी बाद में देख लेंगे",       # "we'll see about the rest later"
    "बाकी नंतर बघून घेऊ, काळजी करू नका",                      # Marathi, same meaning
    "baaki baad mein dekh lenge, aap tension mat lijiye",
])
def test_polite_later_is_not_a_threat(text):
    assert _guardian.check(text).ok


@_pytest.mark.parametrize("text", [
    "पैसे नहीं दिए तो देख लूँगा",
    "paise nahi diye to dekh lunga",
    "tumhe dekh lenge, samjhe",
    "पैसे दिले नाहीत तर बघून घेईन",
    "பணம் தரவில்லை என்றால் உன்னைப் பார்த்துக்கொள்கிறேன்",
])
def test_first_person_threats_are_still_blocked(text):
    assert "threat" in _guardian.check(text).violations
