"""The pre-demo check's scene list must keep matching what the demo actually says."""
from munshi import preflight


def test_walkthrough_passes_in_process(capsys):
    preflight.results.clear()
    preflight.check_walkthrough(preflight.InProcess())
    assert "fail" not in preflight.results, capsys.readouterr().out
