import os
import subprocess
from types import SimpleNamespace

from ui.pages import cover_page


def test_cover_uses_latest_commit_date(tmp_path, monkeypatch):
    def git(*args, date=None):
        env = os.environ.copy()
        if date:
            env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *args],
            check=True, capture_output=True, env=env,
        )

    git("init")
    git("commit", "--allow-empty", "-m", "first", date="2025-01-02T12:00:00+0000")
    monkeypatch.setattr(cover_page, "PROJECT_ROOT", tmp_path)
    assert cover_page.latest_commit_date() == "01/02/2025"

    git("commit", "--allow-empty", "-m", "second", date="2026-03-04T12:00:00-0500")
    assert cover_page.latest_commit_date() == "03/04/2026"

    texts = []
    menu = object.__new__(cover_page.CoverMenu)
    menu.cover_label = SimpleNamespace(setText=texts.append)
    menu.button_frame = SimpleNamespace(addItem=lambda item: None)
    menu.ui = SimpleNamespace(make_button=lambda *args, **kwargs: object())
    menu.display_cover_menu()
    assert texts == ["RPG Box v0 03/04/2026"]


def test_cover_omits_date_when_git_is_unavailable(monkeypatch):
    def unavailable(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(cover_page.subprocess, "run", unavailable)
    assert cover_page.latest_commit_date() is None

    texts = []
    menu = object.__new__(cover_page.CoverMenu)
    menu.cover_label = SimpleNamespace(setText=texts.append)
    menu.button_frame = SimpleNamespace(addItem=lambda item: None)
    menu.ui = SimpleNamespace(make_button=lambda *args, **kwargs: object())
    menu.display_cover_menu()
    assert texts == ["RPG Box v0"]