"""Local regression checks; no account or network required."""
import json
from collections import Counter
from datetime import datetime
from unittest.mock import MagicMock
import pytest

from src import connection, pipeline


@pytest.fixture
def auth_env(monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "ORG-ACCOUNT")
    monkeypatch.setenv("SNOWFLAKE_USER", "sample-user")


def test_mfa_config(auth_env, monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_AUTHENTICATOR", "1")
    answers = iter(["sample-password", "123456"])
    monkeypatch.setattr(connection, "getpass", lambda _: next(answers))
    config = connection.build_config()
    assert config["authenticator"] == "username_password_mfa"
    assert config["passcode"] == "123456"
    assert not {"role", "database", "warehouse", "schema"} & config.keys()


def test_browser_sso_does_not_request_password(auth_env, monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_AUTHENTICATOR", "2")
    monkeypatch.setattr(connection, "getpass", lambda _: pytest.fail("Unexpected password prompt"))
    config = connection.build_config()
    assert config["authenticator"] == "externalbrowser"
    assert "password" not in config and "passcode" not in config


def test_empty_password_rejected(auth_env, monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_AUTHENTICATOR", "1")
    monkeypatch.setattr(connection, "getpass", lambda _: "")
    with pytest.raises(ValueError, match="Password cannot be empty"):
        connection.build_config()


def test_password_mode(auth_env, monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_AUTHENTICATOR", "3")
    monkeypatch.setattr(connection, "getpass", lambda _: "sample-password")
    config = connection.build_config()
    assert config["authenticator"] == "snowflake"
    assert "passcode" not in config


def test_mfa_push_config(auth_env, monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_AUTHENTICATOR", "1")
    answers = iter(["sample-password", ""])
    monkeypatch.setattr(connection, "getpass", lambda _: next(answers))
    assert "passcode" not in connection.build_config()


def test_login_error_message():
    exc = MagicMock(errno=390100)
    assert "LOGIN_NAME" in connection.explain_error(exc)


def test_source_files():
    assert [p.name for p in pipeline.source_files(pipeline.MEMBER_PATTERN)] == [
        "members_20240115.txt", "members_20240116.txt"]
    assert [p.name for p in pipeline.source_files(pipeline.REDEMPTION_PATTERN)] == [
        "redemptions_20240115.txt"]


def test_no_matching_files(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)
    with pytest.raises(ValueError, match="No source files"):
        pipeline.source_files(pipeline.MEMBER_PATTERN)


def test_sample_member_outcomes():
    latest = {}
    n = 0
    for path in pipeline.source_files(pipeline.MEMBER_PATTERN):
        date = datetime.strptime(path.stem.split("_")[1], "%Y%m%d")
        rows = path.read_text().splitlines()
        assert rows[0].startswith("|H|")
        for line in rows[1:]:
            parts = line.split("|")
            assert len(parts) in (12, 13)
            assert parts[:2] == ["", "D"]
            n += 1
            member_id, country = parts[3], parts[9]
            if member_id not in latest or date >= latest[member_id][0]:
                latest[member_id] = (date, {"AU": "AUS", "PHIL": "PHL"}.get(country, country))
    assert n == 6 and len(latest) == 5
    assert latest["223458"][1] == "USA"
    assert Counter(country for _, country in latest.values()) == {
        "USA": 2, "CAN": 1, "AUS": 1, "PHL": 1}


def test_sample_redemption_outcomes():
    payload = json.loads(pipeline.source_files(pipeline.REDEMPTION_PATTERN)[0].read_text())
    assert payload["member_id"] == "223457"
    rows = payload["redemptions"]
    assert len(rows) == 2
    assert sum(r["miles_redeemed"] for r in rows if r["status"] == "COMPLETED") == 12000
    assert sum(r["miles_redeemed"] for r in rows) == 17000


def test_pipeline_order(monkeypatch):
    events = []
    conn = MagicMock()
    monkeypatch.setattr(pipeline, "get_connection", lambda: conn)
    monkeypatch.setattr(pipeline, "execute_sql_file", lambda c, name: events.append(name))
    monkeypatch.setattr(pipeline, "upload_files", lambda c, files, stage: events.append(stage))
    monkeypatch.setattr(pipeline, "verify_loaded_files", lambda *a: events.append("loaded"))
    monkeypatch.setattr(pipeline, "verify_results", lambda c: events.append("verify"))
    pipeline.run_pipeline()
    assert events == pipeline.SQL_FILES[:2] + [pipeline.MEMBER_STAGE,
        pipeline.REDEMPTION_STAGE, pipeline.SQL_FILES[2], "loaded"] + pipeline.SQL_FILES[3:] + ["verify"]


def test_upload_txt_redemption():
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.fetchall.side_effect = [[], [("UPLOADED",)]]
    cursor.description = [("status",)]
    pipeline.upload_files(conn, pipeline.source_files(pipeline.REDEMPTION_PATTERN),
                          pipeline.REDEMPTION_STAGE)
    assert "redemptions_20240115.txt" in cursor.execute.call_args.args[0]


def test_failed_upload_raises():
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.fetchall.side_effect = [[], [("ERROR",)]]
    cursor.description = [("status",)]
    with pytest.raises(RuntimeError, match="PUT failed"):
        pipeline.upload_files(conn, pipeline.source_files(pipeline.REDEMPTION_PATTERN),
                              pipeline.REDEMPTION_STAGE)


def test_sql_regressions():
    scripts = {name: (pipeline.SQL_DIR / name).read_text().upper()
               for name in pipeline.SQL_FILES}
    assert "TRUNCATE TABLE" not in scripts["04_validations.sql"]
    assert scripts["03_data_loading.sql"].count("COPY INTO") == 2
    assert scripts["05_staging.sql"].count("INSERT OVERWRITE") == 1
    assert scripts["05_staging.sql"].index("CREATE TABLE") < scripts["05_staging.sql"].index("INSERT OVERWRITE")
    assert scripts["06_country_transformations.sql"].count("MERGE INTO") == 5
    assert scripts["06_country_transformations.sql"].count("BEGIN TRANSACTION;") == 1
    assert scripts["06_country_transformations.sql"].count("COMMIT;") == 1
    assert "20240115" not in scripts["03_data_loading.sql"]
