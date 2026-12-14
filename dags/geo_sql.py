"""SQL used by the geo_etl DAG, kept in plain Python so it can be unit tested without Airflow."""

FRESHNESS_SQL = "SELECT count(*) FROM telemetry_raw WHERE ts > now() - interval '5 minutes'"

# Share of rows in the last hour with impossible values (speed outside 0-200 km/h, battery outside 0-100).
QUALITY_SQL = """
SELECT coalesce(
         avg((speed_kmh NOT BETWEEN 0 AND 200 OR battery NOT BETWEEN 0 AND 100)::int),
         0
       )
FROM telemetry_raw
WHERE ts > now() - interval '1 hour'
"""

# Re-computes the previous hour and the current partial hour; safe to run repeatedly.
HOURLY_ROLLUP_SQL = """
INSERT INTO device_hourly (hour, device_id, n_points, avg_speed, distance_km)
SELECT date_trunc('hour', ts),
       device_id,
       count(*),
       avg(speed_kmh),
       coalesce(ST_Length(ST_MakeLine(geom ORDER BY ts)::geography) / 1000, 0)
FROM telemetry_raw
WHERE ts >= date_trunc('hour', now() - interval '1 hour')
GROUP BY 1, 2
ON CONFLICT (hour, device_id) DO UPDATE
   SET n_points    = EXCLUDED.n_points,
       avg_speed   = EXCLUDED.avg_speed,
       distance_km = EXCLUDED.distance_km;
"""

# An event is a change of inside/outside between two consecutive points of one device.
# The window overlaps the schedule; UNIQUE + ON CONFLICT keeps re-runs idempotent.
GEOFENCE_EVENTS_SQL = """
WITH pts AS (
    SELECT t.ts, t.device_id, g.id AS fence_id, ST_Within(t.geom, g.geom) AS inside
    FROM telemetry_raw t
    CROSS JOIN geofences g
    WHERE t.ts > now() - interval '20 minutes'
),
flagged AS (
    SELECT ts, device_id, fence_id, inside,
           LAG(inside) OVER (PARTITION BY device_id, fence_id ORDER BY ts) AS was_inside
    FROM pts
)
INSERT INTO geofence_events (ts, device_id, fence_id, event)
SELECT ts, device_id, fence_id, CASE WHEN inside THEN 'enter' ELSE 'exit' END
FROM flagged
WHERE was_inside IS NOT NULL AND inside <> was_inside
ON CONFLICT DO NOTHING;
"""

RETENTION_SQL = "SELECT drop_chunks('telemetry_raw', INTERVAL '7 days');"
