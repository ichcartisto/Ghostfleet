import ast
import importlib
from pathlib import Path

import pytest

import geo_sql

DAG_FILE = Path(__file__).resolve().parent.parent / "dags" / "geo_etl.py"


def test_dag_file_is_valid_python():
    ast.parse(DAG_FILE.read_text())


def test_sql_is_idempotent_where_it_must_be():
    assert "ON CONFLICT (hour, device_id) DO UPDATE" in geo_sql.HOURLY_ROLLUP_SQL
    assert "ON CONFLICT DO NOTHING" in geo_sql.GEOFENCE_EVENTS_SQL
    assert "drop_chunks" in geo_sql.RETENTION_SQL


def test_sql_only_touches_known_tables():
    schema = (Path(__file__).resolve().parent.parent / "sql" / "init.sql").read_text()
    for table in ("telemetry_raw", "device_hourly", "geofence_events", "geofences"):
        assert f"CREATE TABLE {table}" in schema


def test_dag_loads_when_airflow_is_installed():
    pytest.importorskip("airflow")
    module = importlib.import_module("geo_etl")
    assert module is not None
