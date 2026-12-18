"""Error reports (Sentry) carry no personal data: no user, IP address,
cookies, form data, nor passwords or tokens (also nested)."""

import flask
import sentry_sdk
from mock import patch
from sentry_sdk.transport import Transport

from art17.app import create_app
from art17.sentry import FILTERED, scrub
from testsuite.conftest import TEST_CONFIG

DSN = "https://k@sentry.example.com/1"


class Captured(Transport):
    def __init__(self, options=None):
        super().__init__(options)
        self.events = []

    def capture_envelope(self, envelope):
        event = envelope.get_event()
        if event:
            self.events.append(event)


def test_sentry_is_not_set_up_without_dsn(app):
    with patch("art17.sentry.sentry_sdk.init") as init:
        create_app(dict(TEST_CONFIG), testing=True)
    assert not init.called


def test_sentry_collects_no_personal_data(app):
    with patch("art17.sentry.sentry_sdk.init") as init:
        create_app(dict(TEST_CONFIG, SENTRY_DSN=DSN), testing=True)
    options = init.call_args.kwargs["data_collection"]
    assert options["user_info"] is False
    assert options["cookies"] == {"mode": "off"}
    assert options["http_bodies"] == []
    assert options["stack_frame_variables"]["mode"] == "denylist"


def test_scrub_nested_values():
    event = {
        "extra": {"form": {"password": "p", "new_password": "n", "name": "x"}},
        "frames": [{"vars": {"CSRF_TOKEN": "t", "items": [{"secret": "s"}]}}],
    }
    assert scrub(event) == {
        "extra": {"form": {"password": FILTERED, "new_password": FILTERED, "name": "x"}},
        "frames": [{"vars": {"CSRF_TOKEN": FILTERED, "items": [{"secret": FILTERED}]}}],
    }


def test_scrub_url_parameters_in_text():
    text = "<Request 'http://x/reset?token=abc&q=1&csrf_token=d#top' [GET]>"
    assert scrub(text) == (
        "<Request 'http://x/reset?token=[Filtered]&q=1&csrf_token=[Filtered]#top' [GET]>"
    )


def test_error_report(app):
    """A real event, through the Flask integration and the filters."""
    transport = Captured()
    init = sentry_sdk.init
    with patch("art17.sentry.sentry_sdk.init") as patched:
        test_app = create_app(dict(TEST_CONFIG, SENTRY_DSN=DSN), testing=True)

    @test_app.route("/_test_error", methods=["POST"])
    def error():
        # stack frame variables (the values are built here: the source lines
        # around the error are sent too)
        password = "hun" + "ter2"  # noqa: F841
        settings = {"nested": {"secret_key": "s3" + "cr3t"}}  # noqa: F841
        raise RuntimeError("boom")

    try:
        # the options the app asked for, with a transport keeping the events
        init(**patched.call_args.kwargs, transport=transport)
        client = test_app.test_client()
        client.set_cookie("session", "the-session")
        try:
            client.post(
                "/_test_error?token=t0k&q=ok",
                data={"password": "form-pass", "comment": "personal"},
                headers={"X-Forwarded-For": "10.1.2.3", "Authorization": "Basic x"},
            )
        except RuntimeError:
            pass
        sentry_sdk.flush()
    finally:
        init()  # turn Sentry off for the other tests
        flask.g.pop("_login_user", None)

    assert transport.events, "no event captured"
    text = repr(transport.events)
    for secret in (
        "hunter2",
        "s3cr3t",
        "form-pass",
        "personal",
        "the-session",
        "10.1.2.3",
        "Basic x",
        "t0k",
    ):
        assert secret not in text, secret
    event = transport.events[-1]
    assert "user" not in event or not event["user"].get("ip_address")
    assert "boom" in text
