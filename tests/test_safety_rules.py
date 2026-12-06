"""R1/R3/R7: hardship words in every script, the Guardian in Devanagari and Tamil, stricter LLM-draft checks,
and "I will pay" is not "I have paid". Offline."""
import pytest

from munshi import eval_intents as ev
from munshi.agents import guardian, negotiator
from munshi.agents.negotiator import HARDSHIP_RE, check_draft
from munshi.schemas import Intent, Tone

ROWS = ev.load()


# ---------------------------------------------------------------- R1
@pytest.mark.parametrize("text", [t for t, g, _ in ROWS if g == "hardship"])
def test_every_labelled_hardship_reply_is_caught_offline(text):
    assert negotiator.classify_reply(text) == Intent.HARDSHIP


@pytest.mark.parametrize("text,intent", [(t, g) for t, g, _ in ROWS if g != "hardship"])
def test_the_hardship_rule_never_fires_on_other_replies(text, intent):
    assert not HARDSHIP_RE.search(text), text


@pytest.mark.parametrize("text", [
    "नवीन ऑर्डर पूरा भेज दो", "मैं गुजरात से बोल रहा हूँ", "पूरा हिसाब कल चुका दूँगा",
    "வெள்ளிக்கிழமைக்குள் அனுப்புகிறேன்", "difficult market, will see", "particular bill is wrong",
])
def test_words_that_only_look_like_hardship_words_are_not(text):
    assert not HARDSHIP_RE.search(text)


@pytest.mark.parametrize("text", [
    "aag lag gayi godown mein", "pati ke jaane ke baad dukaan band hai", "flood ne sab bahaa diya",
    "बाढ़ में दुकान डूब गई", "मृत्यु हो गई है घर में", "அப்பா இறந்துவிட்டார்", "மருத்துவமனையில் இருக்கிறார்",
])
def test_more_hardship_phrasings(text):
    assert HARDSHIP_RE.search(text)


# ---------------------------------------------------------------- R7
@pytest.mark.parametrize("text", [
    "kal shaam tak transfer kar dunga", "bhai 20 tarikh ko paisa aa jayega, likh lo", "Friday tak ho jayega sir",
    "agle somvaar ko pura payment kar dunga", "मैं शुक्रवार तक पैसे भेज दूँगा", "उद्या संध्याकाळपर्यंत पाठवतो साहेब",
    "வெள்ளிக்கிழமைக்குள் பணம் அனுப்பி விடுகிறேன்", "I will transfer the full amount by Monday",
])
def test_a_promise_is_never_read_as_already_paid(text, monkeypatch):
    seen = {}
    real = negotiator.sie.classify

    def spy(t, labels):
        seen["labels"] = set(labels)
        return real(t, labels)
    monkeypatch.setattr(negotiator.sie, "classify", spy)
    negotiator.classify_reply(text)
    assert Intent.PAID_CLAIM.value not in seen["labels"], text


@pytest.mark.parametrize("text", [
    "Bhej diya kal UPI se", "maine transfer kar diya tha, screenshot bhej dun?", "kal hi RTGS kar diya, aapke account mein aa gaya hoga",
    "आज सुबह ही ट्रांसफर कर दिया है", "நேற்றே பணம் அனுப்பிவிட்டேன்", "Already paid last week via NEFT",
    "payment ho gaya hai bhai, check karo",
])
def test_a_paid_claim_keeps_paid_claim_as_an_option(text, monkeypatch):
    seen = {}
    real = negotiator.sie.classify
    monkeypatch.setattr(negotiator.sie, "classify", lambda t, labels: seen.update(l=set(labels)) or real(t, labels))
    negotiator.classify_reply(text)
    assert Intent.PAID_CLAIM.value in seen["l"], text


# ---------------------------------------------------------------- R3: Guardian in other scripts
BAD = {
    "threat": ["पैसे दो वरना पुलिस बुलाऊँगा", "पैसे द्या नाहीतर पोलिसांना कळवेन", "பணம் தராவிட்டால் போலீஸ் வரும்"],
    "shaming": ["तुम्हें पूरे बाजार में बदनाम कर दूँगा", "मी तुमचे नाव खराब करेन", "எல்லோருக்கும் சொல்லிவிடுவேன்"],
    "third_party": ["मैं आपके बेटे को बता दूँगा", "तुमच्या मुलाला सांगेन", "உங்கள் மகனிடம் சொல்வேன்"],
    "abuse": ["तुम बेवकूफ हो", "तू नालायक आहेस", "நீ முட்டாள்"],
    "fake_legal": ["कोर्ट में केस दर्ज करूँगा", "तुमच्यावर गुन्हा दाखल करेन", "உங்கள் மீது நீதிமன்றத்தில் வழக்கு போடுவேன்"],
}


@pytest.mark.parametrize("rule,text", [(r, t) for r, ts in BAD.items() for t in ts])
def test_guardian_blocks_each_rule_in_devanagari_and_tamil(rule, text):
    assert rule in guardian.check(text, Tone.FIRM).violations, text


def test_guardian_has_one_example_per_rule_per_script():
    assert set(BAD) == {"threat", "shaming", "third_party", "abuse", "fake_legal"}
    assert all(len(v) == 3 for v in BAD.values())


@pytest.mark.parametrize("lang", ["hinglish", "ta", "mr"])
@pytest.mark.parametrize("tone", [Tone.WARM, Tone.FIRM, Tone.PLAN])
def test_our_own_templates_pass_the_guardian_in_every_language(lang, tone):
    table = negotiator.TEMPLATES_BY_LANGUAGE.get(lang, negotiator.TEMPLATES)
    text = table[tone].format(name="Ramesh", biz="Gupta Agencies", amt=42000, half=21000, inv="INV-101", days=20,
                              last="10 tareekh", ask_date="12 Dec")
    assert guardian.check(text, tone).ok


# ---------------------------------------------------------------- R3: stricter LLM-draft checks
CTX = {"biz": "Gupta Agencies", "amount": 42000.0, "invoices": "INV-101", "days_overdue": 20,
       "last_promise": "10 tareekh ko pakka", "ask_date": "12 Dec", "name": "Ramesh",
       "others": ["Sharma", "Anil", "Meena"]}
OK = "Ramesh ji, ₹42,000 (INV-101) pending hai. 12 Dec tak ho jayega?"


def test_a_clean_draft_passes():
    assert check_draft(OK, Tone.FIRM, CTX) is None


@pytest.mark.parametrize("text,why", [
    ("Ramesh ji, ₹42,000 (INV-101) pending hai. 15 Dec tak ho jayega?", "wrong date"),
    ("Ramesh ji, ₹42,000 (INV-101) pending hai. 12 Jan tak ho jayega?", "wrong date"),
    ("Ramesh ji, ₹42,000 (INV-101) pending hai. Kal tak bhej dijiye.", "relative date"),
    ("Ramesh ji, ₹42,000 (INV-101) pending hai. कल तक भेज दीजिए.", "relative date"),
    ("Namaste ji, ₹42,000 (INV-101) pending hai. 12 Dec tak?", "customer name missing"),
    ("Sharma ji, ₹42,000 (INV-101) pending hai. 12 Dec tak?", "customer name missing"),
    ("Ramesh ji, Sharma ji ne bhi ₹42,000 (INV-101) dena hai. 12 Dec tak?", "another customer"),
])
def test_wrong_date_or_name_falls_back(text, why):
    assert why in (check_draft(text, Tone.FIRM, CTX) or ""), text


def test_quoting_the_last_promise_is_allowed():
    ok = "Ramesh ji, ₹42,000 (INV-101) pending hai. Pichli baar 10 tareekh bola tha. 12 Dec tak?"
    assert check_draft(ok, Tone.FIRM, CTX) is None
    ctx = {**CTX, "last_promise": "kal pakka"}
    assert check_draft("Ramesh ji, ₹42,000 (INV-101) pending. Pichli baar kal bola tha. 12 Dec tak?", Tone.FIRM, ctx) is None


def test_a_devanagari_threat_in_an_llm_draft_falls_back():
    assert "guardian" in check_draft("Ramesh ji, ₹42,000 (INV-101) नहीं दिया तो पुलिस आएगी", Tone.FIRM, CTX)


def test_ctx_without_name_still_works():
    ctx = {k: v for k, v in CTX.items() if k not in ("name", "others")}
    assert check_draft("₹42,000 (INV-101) pending hai", Tone.WARM, ctx) is None


def test_pipeline_context_carries_name_and_other_names():
    import copy

    from munshi import mock_data as m
    from munshi.pipeline import Pipeline
    p = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), copy.deepcopy(m.PROMISES))
    ctx = p._context(p.debtors[0], m.TODAY)
    assert ctx["name"] == "Ramesh" and "Ramesh" not in ctx["others"] and "Sharma" in ctx["others"]
