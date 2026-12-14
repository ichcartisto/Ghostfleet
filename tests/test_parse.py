import json

import pytest

from parse import BadMessage, parse_message

TOPIC = "fleet/dev-001/telemetry"


def msg(**overrides):
    body = {"ts": 1700000000.5, "lat": 40.7, "lon": -74.0, "speed_kmh": 42.0, "heading": 90, "battery": 80}
    body.update(overrides)
    return json.dumps(body).encode()


def test_valid_message_becomes_a_row():
    row = parse_message(TOPIC, msg())
    assert row == (1700000000.5, "dev-001", -74.0, 40.7, 42.0, 90.0, 80.0)


def test_optional_fields_may_be_missing():
    payload = json.dumps({"ts": 1, "lat": 1, "lon": 2}).encode()
    assert parse_message(TOPIC, payload) == (1.0, "dev-001", 2.0, 1.0, None, None, None)


@pytest.mark.parametrize(
    "topic",
    ["fleet/telemetry", "other/dev-001/telemetry", "fleet/dev-001/status", "fleet//telemetry"],
)
def test_bad_topics_are_rejected(topic):
    with pytest.raises(BadMessage):
        parse_message(topic, msg())


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        b"\xff\xfe",
        b"[1, 2, 3]",
        b'{"ts": 1, "lat": 1}',
        b'{"ts": "x", "lat": 1, "lon": 2}',
        msg(lat=91),
        msg(lon=-181),
        msg(speed_kmh="fast"),
        b'{"ts": 1, "lat": NaN, "lon": 2}',
    ],
)
def test_bad_payloads_are_rejected(payload):
    with pytest.raises(BadMessage):
        parse_message(TOPIC, payload)
