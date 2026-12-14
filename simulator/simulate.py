"""Synthetic fleet simulator.

Each device does a random walk around a city centre and publishes GPS telemetry
to ``fleet/<device_id>/telemetry`` every tick.
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
import time

CENTER = (float(os.getenv("CENTER_LAT", "40.7128")), float(os.getenv("CENTER_LON", "-74.0060")))
RADIUS_DEG = float(os.getenv("RADIUS_DEG", "0.06"))
KM_PER_DEG_LAT = 111.0
MAX_SPEED_KMH = 90.0


def make_devices(n, rng=random, center=CENTER, spread=0.05):
    """Create ``n`` devices scattered around ``center``."""
    return [
        {
            "id": f"dev-{i:03d}",
            "lat": center[0] + rng.uniform(-spread, spread),
            "lon": center[1] + rng.uniform(-spread, spread),
            "hdg": rng.uniform(0, 360),
            "spd": rng.uniform(20, 60),
            "bat": 100.0,
        }
        for i in range(n)
    ]


def step_device(d, dt, rng=random, center=CENTER, radius=RADIUS_DEG):
    """Advance one device by ``dt`` seconds (heading 0 = north, 90 = east)."""
    d["hdg"] = (d["hdg"] + rng.gauss(0, 15)) % 360
    d["spd"] = max(0.0, min(MAX_SPEED_KMH, d["spd"] + rng.gauss(0, 3)))

    # Steer back toward the centre when the device wanders too far away.
    dlat, dlon = d["lat"] - center[0], d["lon"] - center[1]
    if math.hypot(dlat, dlon) > radius:
        d["hdg"] = math.degrees(math.atan2(-dlon, -dlat)) % 360

    step_km = d["spd"] * dt / 3600
    heading = math.radians(d["hdg"])
    d["lat"] += step_km / KM_PER_DEG_LAT * math.cos(heading)
    d["lon"] += step_km / (KM_PER_DEG_LAT * math.cos(math.radians(d["lat"]))) * math.sin(heading)

    d["bat"] = 100.0 if d["bat"] <= 0 else max(0.0, d["bat"] - 0.01 * dt / 2)
    return d


def topic(d):
    return f"fleet/{d['id']}/telemetry"


def payload(d, now):
    return {
        "ts": round(now, 3),
        "lat": round(d["lat"], 6),
        "lon": round(d["lon"], 6),
        "speed_kmh": round(d["spd"], 1),
        "heading": round(d["hdg"], 1),
        "battery": round(d["bat"], 2),
    }


def main() -> None:
    import paho.mqtt.client as mqtt

    host = os.getenv("MQTT_HOST", "localhost")
    port = int(os.getenv("MQTT_PORT", "1883"))
    n = int(os.getenv("N_DEVICES", "50"))
    tick = float(os.getenv("TICK_SECONDS", "2"))
    seed = os.getenv("SEED")
    rng = random.Random(int(seed)) if seed else random.Random()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if os.getenv("MQTT_USER"):
        client.username_pw_set(os.environ["MQTT_USER"], os.getenv("MQTT_PASSWORD", ""))

    for attempt in range(1, 31):
        try:
            client.connect(host, port)
            break
        except OSError as exc:
            print(f"broker not ready ({exc}); retry {attempt}/30", flush=True)
            time.sleep(2)
    else:
        sys.exit("could not reach the MQTT broker")

    client.loop_start()
    devices = make_devices(n, rng)
    print(f"publishing {n} devices to {host}:{port} every {tick}s", flush=True)
    try:
        while True:
            started = time.monotonic()
            now = time.time()
            for d in devices:
                step_device(d, tick, rng)
                client.publish(topic(d), json.dumps(payload(d, now)), qos=1)
            time.sleep(max(0.0, tick - (time.monotonic() - started)))
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
