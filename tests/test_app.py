from liza_codex_app_new.app import main


def test_main_runs(capsys):
    main()
    out = capsys.readouterr().out
    assert "Hello from liza_codex_app_new" in out
