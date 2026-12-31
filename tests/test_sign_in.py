"""Connecting and signing in from the cover screen."""

from types import SimpleNamespace

import pytest
from direct.showbase.MessengerGlobal import messenger
from direct.showbase.ShowBase import ShowBase
from panda3d.core import loadPrcFileData

from client import ClientSession, SessionStatus
from client.session import ClientSession as _  # noqa
from local_game import LocalGame
from master_fsm import MasterFSM
from protocol.auth import (
    PROTOCOL_VERSION,
    Credentials,
    Hello,
    decode_welcome,
    encode_hello,
)
from server import GameServer
from server.auth import Account, AuthenticationError
import ui_fsm


class TokenCheck:
    def authenticate(self, credentials):
        if credentials.method == "token" and credentials.secret == "letmein":
            return Account("acct-1", "Ada")
        raise AuthenticationError("Wrong token.")


def test_local_sign_in_is_silent_and_reused():
    session = ClientSession(GameServer())
    assert session.status is SessionStatus.SIGNED_OUT and session.client is None
    client = session.sign_in()
    assert session.status is SessionStatus.SIGNED_IN
    assert client.account_name == "Local player"
    assert session.sign_in() is client
    session.sign_out()
    assert session.status is SessionStatus.SIGNED_OUT and session.client is None
    with pytest.raises(PermissionError):
        client.refresh()


def test_server_binds_the_authenticated_account():
    server = GameServer(authenticator=TokenCheck())
    refused = ClientSession(server)
    assert refused.sign_in() is None
    assert (refused.status, refused.error) == (SessionStatus.FAILED, "Wrong token.")

    session = ClientSession(server, lambda: Credentials("token", secret="letmein"))
    client = session.sign_in()
    assert server.account_for(client.player_id) == Account("acct-1", "Ada")


@pytest.mark.parametrize(
    "hello", ["garbage", encode_hello(Hello(protocol_version=PROTOCOL_VERSION + 1))]
)
def test_bad_handshakes_open_no_connection(hello):
    text, connection = GameServer().open(hello)
    assert connection is None and not decode_welcome(text).accepted


def test_unreachable_server_can_be_retried():
    server = GameServer()
    attempts = []

    def open_(hello):
        attempts.append(hello)
        if len(attempts) == 1:
            raise ConnectionError("down")
        return server.open(hello)

    session = ClientSession(SimpleNamespace(open=open_))
    assert session.sign_in() is None and session.error
    assert session.sign_in() is not None and not session.error


def test_secrets_stay_out_of_repr():
    assert "hunter2" not in repr(Hello(credentials=Credentials(secret="hunter2")))


def test_cover_play_signs_in(monkeypatch):
    monkeypatch.setattr(ui_fsm, "ENABLE_TEST_PAGES", False)
    monkeypatch.setattr(ui_fsm, "ensure_drawings", lambda: None)
    monkeypatch.setattr(ui_fsm, "ensure_paper", lambda: None)
    loadPrcFileData("", "window-type offscreen\naudio-library-name null")
    base = ShowBase()
    fsm = None
    try:
        game = LocalGame()
        fsm = MasterFSM(base, game)
        fsm.request("Cover")
        assert fsm.client is None

        offered = [Credentials("unknown")]
        game.client_session._credentials = lambda: offered[0]
        messenger.send("p")
        assert fsm.state == "Cover" and fsm.client is None
        assert "Unsupported" in fsm.cover_page.cover_label["text"]

        offered[0] = Credentials()
        messenger.send("p")
        assert fsm.state == "Main" and fsm.client is not None

        with pytest.raises(SystemExit):
            fsm.handle_main_done()
        assert game.client_session.status is SessionStatus.SIGNED_OUT
    finally:
        if fsm is not None:
            fsm.request("Off")
        base.destroy()
