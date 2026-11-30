"""The CLI on recordings: no model, no network."""

from guardy.cli import main


def test_tools_command_shows_all_three_legs(capsys):
    assert main(["tools"]) == 0
    out = capsys.readouterr().out
    assert "All three: data can leak." in out and "fetch_url" in out


def test_replay_without_recordings_reports_errors(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GUARDY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("GUARDY_RUNS_DIR", str(tmp_path / "runs"))
    assert main(["run", "--suite", "utility"]) == 0
    out = capsys.readouterr().out
    assert "15 case(s) not scored" in out
