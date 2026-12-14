"""MQTT -> PostGIS ingestor.

Subscribes to ``fleet/+/telemetry`` with a persistent session, validates each
message, and writes rows to the database in batches. Messages that fail
validation are kept in ``telemetry_dead_letter``.
"""

from __future__ import annotations

import logging
import os
import queue
import signal
import threading
import time

import paho.mqtt.client as mqtt
import psycopg2
from psycopg2.extras import execute_values

from parse import BadMessage, parse_message

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ingestor")

TOPIC = os.getenv("MQTT_TOPIC", "fleet/+/telemetry")
BATCH_SECONDS = float(os.getenv("BATCH_SECONDS", "2"))
MAX_BATCH = int(os.getenv("MAX_BATCH", "5000"))

INSERT_SQL = """
    INSERT INTO telemetry_raw (ts, device_id, geom, speed_kmh, heading, battery)
    VALUES %s
"""
ROW_TEMPLATE = "(to_timestamp(%s), %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326), %s, %s, %s)"
DEAD_SQL = "INSERT INTO telemetry_dead_letter (topic, payload, error) VALUES %s"

rows_q: queue.Queue = queue.Queue()
dead_q: queue.Queue = queue.Queue()
stop = threading.Event()


def connect_db():
    while not stop.is_set():
        try:
            return psycopg2.connect(
                host=os.getenv("PGHOST", "db"),
                port=os.getenv("PGPORT", "5432"),
                dbname=os.getenv("PGDATABASE", "geo"),
                user=os.getenv("PGUSER", "postgres"),
                password=os.getenv("PGPASSWORD", "geo"),
            )
        except psycopg2.OperationalError as exc:
            log.warning("database not ready: %s", str(exc).strip())
            time.sleep(2)
    raise SystemExit(0)


def drain(q: queue.Queue, limit: int) -> list:
    items = []
    while len(items) < limit:
        try:
            items.append(q.get_nowait())
        except queue.Empty:
            break
    return items


def write(conn, rows: list, dead: list) -> None:
    if not rows and not dead:
        return
    with conn, conn.cursor() as cur:
        if rows:
            execute_values(cur, INSERT_SQL, rows, template=ROW_TEMPLATE)
        if dead:
            execute_values(cur, DEAD_SQL, dead)
    log.info("wrote %d rows, %d dead letters", len(rows), len(dead))


def flush_loop() -> None:
    conn = connect_db()
    pending: list = []
    dead: list = []
    while True:
        stopping = stop.wait(BATCH_SECONDS)
        pending += drain(rows_q, MAX_BATCH)
        dead += drain(dead_q, MAX_BATCH)
        try:
            write(conn, pending, dead)
            pending, dead = [], []
        except psycopg2.Error as exc:
            log.error("write failed, will retry: %s", str(exc).strip())
            try:
                conn.close()
            except psycopg2.Error:
                pass
            if stopping:
                log.error("shutting down with %d rows unsaved", len(pending))
            else:
                conn = connect_db()
        if stopping:
            break
    conn.close()


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        log.error("MQTT connect failed: %s", reason_code)
        return
    log.info("connected to broker, subscribing to %s", TOPIC)
    client.subscribe(TOPIC, qos=1)


def on_message(client, userdata, msg):
    try:
        rows_q.put(parse_message(msg.topic, msg.payload))
    except BadMessage as exc:
        dead_q.put((msg.topic, msg.payload.decode("utf-8", "replace"), str(exc)))


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    flusher = threading.Thread(target=flush_loop, name="flusher")
    flusher.start()

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=os.getenv("MQTT_CLIENT_ID", "geo-ingestor"),
        clean_session=False,  # persistent session: the broker queues QoS 1 messages while we are away
    )
    if os.getenv("MQTT_USER"):
        client.username_pw_set(os.environ["MQTT_USER"], os.getenv("MQTT_PASSWORD", ""))
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.connect_async(os.getenv("MQTT_HOST", "mosquitto"), int(os.getenv("MQTT_PORT", "1883")))
    client.loop_start()

    stop.wait()
    log.info("shutting down")
    client.loop_stop()
    client.disconnect()
    flusher.join(timeout=15)


if __name__ == "__main__":
    main()
