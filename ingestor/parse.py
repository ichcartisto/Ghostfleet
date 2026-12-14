"""Validate and convert one MQTT telemetry message into a database row."""

from __future__ import annotations

import json
import math


class BadMessage(ValueError):
    """The message cannot be stored; it goes to the dead-letter table."""


def _optional_float(value, name):
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise BadMessage(f"{name} is not a number: {value!r}") from exc


def parse_message(topic: str, payload: bytes) -> tuple:
    """Return ``(ts, device_id, lon, lat, speed_kmh, heading, battery)``."""
    parts = topic.split("/")
    if len(parts) != 3 or parts[0] != "fleet" or parts[2] != "telemetry" or not parts[1]:
        raise BadMessage(f"unexpected topic: {topic}")
    device_id = parts[1]

    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise BadMessage(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise BadMessage("payload must be a JSON object")

    try:
        ts = float(data["ts"])
        lat = float(data["lat"])
        lon = float(data["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BadMessage(f"missing or non-numeric field: {exc!r}") from exc

    if not all(math.isfinite(v) for v in (ts, lat, lon)):
        raise BadMessage("ts, lat and lon must be finite numbers")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise BadMessage(f"coordinates out of range: {lat}, {lon}")

    return (
        ts,
        device_id,
        lon,
        lat,
        _optional_float(data.get("speed_kmh"), "speed_kmh"),
        _optional_float(data.get("heading"), "heading"),
        _optional_float(data.get("battery"), "battery"),
    )
