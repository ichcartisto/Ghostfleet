CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- Raw telemetry: one row per MQTT message, partitioned by day.
CREATE TABLE telemetry_raw (
    ts         timestamptz NOT NULL,
    device_id  text NOT NULL,
    geom       geometry(Point, 4326) NOT NULL,
    speed_kmh  real,
    heading    real,
    battery    real
);
SELECT create_hypertable('telemetry_raw', 'ts',
                         chunk_time_interval => INTERVAL '1 day',
                         if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS telemetry_raw_geom_idx ON telemetry_raw USING GIST (geom);
CREATE INDEX IF NOT EXISTS telemetry_raw_device_ts_idx ON telemetry_raw (device_id, ts DESC);

-- Messages the ingestor could not parse.
CREATE TABLE telemetry_dead_letter (
    received_at timestamptz NOT NULL DEFAULT now(),
    topic       text,
    payload     text,
    error       text
);

-- Named zones (geofences) used by the Airflow geofence task.
CREATE TABLE geofences (
    id   serial PRIMARY KEY,
    name text NOT NULL UNIQUE,
    geom geometry(Polygon, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS geofences_geom_idx ON geofences USING GIST (geom);

INSERT INTO geofences (name, geom) VALUES
    ('Midtown',  ST_MakeEnvelope(-74.00, 40.74, -73.96, 40.78, 4326)),
    ('Downtown', ST_MakeEnvelope(-74.03, 40.69, -73.99, 40.73, 4326));

-- Enter / exit events derived from telemetry by Airflow.
CREATE TABLE geofence_events (
    ts        timestamptz NOT NULL,
    device_id text NOT NULL,
    fence_id  int NOT NULL REFERENCES geofences (id),
    event     text NOT NULL CHECK (event IN ('enter', 'exit')),
    UNIQUE (ts, device_id, fence_id, event)
);

-- Hourly per-device summary built by Airflow.
CREATE TABLE device_hourly (
    hour        timestamptz NOT NULL,
    device_id   text NOT NULL,
    n_points    int,
    avg_speed   real,
    distance_km real,
    PRIMARY KEY (hour, device_id)
);
