from munshi import gym


def test_gym_is_deterministic():
    assert gym.run().summary() == gym.run().summary()


def test_guardian_violations_zero():
    assert gym.run().guardian_violations == 0


def test_metrics_in_range():
    r = gym.run()
    assert 0 <= r.recovery_rate <= 1
    assert 0 <= r.relationship_score <= 1
    assert 0 <= r.intent_accuracy <= 1
    assert 0 <= r.reconciliation_accuracy <= 1


def test_honest_and_partial_payers_recovered():
    p = gym.run().per_persona
    assert p["d1"]["paid"] == 42000
    assert p["d5"]["paid"] == 30000


def test_paused_personas_never_pressured():
    p = gym.run().per_persona
    for d in ("d3", "d4", "d6"):
        assert p[d]["nudges"] == 0 and p[d]["sentiment"] == 1.0


def test_unsure_match_goes_to_owner_not_guessed():
    import copy

    from munshi import mock_data as m
    from munshi.pipeline import Pipeline

    p = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), [])
    pay = p.ingest_sms("Rs 100 credited by ZZZ QQQ", m.TODAY)
    assert pay.matched_debtor is None and pay in p.unmatched
    assert not p.payments
