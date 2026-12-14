import random

import simulate


def test_devices_stay_valid_over_many_steps():
    rng = random.Random(42)
    devices = simulate.make_devices(10, rng)
    for _ in range(500):
        for d in devices:
            simulate.step_device(d, 2, rng)
            assert 0 <= d["spd"] <= simulate.MAX_SPEED_KMH
            assert 0 <= d["hdg"] < 360
            assert 0 <= d["bat"] <= 100
            assert -90 <= d["lat"] <= 90 and -180 <= d["lon"] <= 180


def test_devices_do_not_wander_off():
    rng = random.Random(7)
    devices = simulate.make_devices(20, rng)
    for _ in range(2000):
        for d in devices:
            simulate.step_device(d, 2, rng)
    for d in devices:
        assert abs(d["lat"] - simulate.CENTER[0]) < simulate.RADIUS_DEG * 3
        assert abs(d["lon"] - simulate.CENTER[1]) < simulate.RADIUS_DEG * 3


def test_far_device_steers_back_toward_centre():
    d = {
        "id": "dev-x",
        "lat": simulate.CENTER[0] + 0.2,
        "lon": simulate.CENTER[1],
        "hdg": 0.0,
        "spd": 50.0,
        "bat": 100.0,
    }
    before = d["lat"]
    simulate.step_device(d, 2, random.Random(1))
    assert d["lat"] < before


def test_topic_and_payload_shape():
    d = simulate.make_devices(1, random.Random(3))[0]
    assert simulate.topic(d) == "fleet/dev-000/telemetry"
    p = simulate.payload(d, 1_700_000_000.123456)
    assert set(p) == {"ts", "lat", "lon", "speed_kmh", "heading", "battery"}
    assert p["ts"] == 1_700_000_000.123
