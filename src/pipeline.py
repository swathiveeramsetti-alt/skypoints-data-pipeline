"""Run the seven SQL steps and stage immutable daily source files."""
import logging
import re
from pathlib import Path
from snowflake.connector.errors import Error

if __package__:
    from .connection import get_connection, explain_error
else:
    from connection import get_connection, explain_error

BASE_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = BASE_DIR / "sql"
DATA_DIR = BASE_DIR / "data"
LOGGER = logging.getLogger(__name__)

SQL_FILES = [
    "01_setup.sql", "02_raw_tables.sql", "03_data_loading.sql",
    "04_validations.sql", "05_staging.sql", "06_country_transformations.sql",
    "07_json_processing.sql",
]
MEMBER_PATTERN = r"members_\d{8}\.txt"
REDEMPTION_PATTERN = r"redemptions_\d{8}\.(?:txt|json)"
MEMBER_STAGE = "SKYPOINTS_DB.RAW.MEMBER_STAGE"
REDEMPTION_STAGE = "SKYPOINTS_DB.RAW.REDEMPTION_STAGE"


def source_files(pattern):
    files = sorted(p for p in DATA_DIR.iterdir()
                   if p.is_file() and re.fullmatch(pattern, p.name))
    if not files:
        raise ValueError(f"No source files match {pattern} in {DATA_DIR}")
    return files


def execute_sql_file(conn, filename):
    LOGGER.info("Executing %s", filename)
    with (SQL_DIR / filename).open(encoding="utf-8-sig") as stream:
        for cursor in conn.execute_stream(stream, remove_comments=True):
            try:
                LOGGER.info("Query ID: %s", cursor.sfqid)
            finally:
                cursor.close()
    LOGGER.info("Completed %s", filename)


def upload_files(conn, files, stage):
    if stage not in {MEMBER_STAGE, REDEMPTION_STAGE}:
        raise ValueError("Unexpected stage.")
    with conn.cursor() as cursor:
        cursor.execute(f"LIST @{stage}")
        existing = {row[0].split("/")[-1].removesuffix(".gz")
                    for row in cursor.fetchall()}
        for file in files:
            if file.name in existing:
                LOGGER.info("Already staged (immutable input): %s", file.name)
                continue
            LOGGER.info("Uploading %s", file.name)
            with file.open("rb") as stream:
                cursor.execute(f"PUT file:///{file.name} @{stage} "
                               "AUTO_COMPRESS=FALSE OVERWRITE=FALSE",
                               file_stream=stream)
            results = cursor.fetchall()
            columns = [c[0].lower() for c in cursor.description]
            status_idx = columns.index("status")
            if not results or any(str(row[status_idx]).upper() not in
                                  {"UPLOADED", "SKIPPED"} for row in results):
                raise RuntimeError(f"PUT failed for {file.name}: {results}")
            LOGGER.info("Upload result: %s", results)


def verify_loaded_files(conn, members, redemptions):
    with conn.cursor() as cursor:
        for table, files in (("RAW.RAW_MEMBERS", members),
                             ("RAW.RAW_REDEMPTIONS", redemptions)):
            cursor.execute(f"SELECT DISTINCT SOURCE_FILE FROM {table}")
            loaded = {row[0].split("/")[-1].removesuffix(".gz")
                      for row in cursor.fetchall()}
            missing = {file.name for file in files} - loaded
            if missing:
                raise RuntimeError(f"{table}: no loaded rows for {sorted(missing)}. "
                                   "Check COPY history and stage contents.")


def verify_results(conn):
    tables = [
        "RAW.RAW_MEMBERS", "STAGING.STG_MEMBERS", "TARGET.VW_ALL_MEMBERS",
        "RAW.RAW_REDEMPTIONS", "STAGING.STG_REDEMPTIONS",
        "TARGET.REDEMPTION_TRANSACTIONS", "AUDIT.REJECTED_MEMBERS",
        "AUDIT.REJECTED_REDEMPTIONS",
    ]
    checks = {
        "duplicate target members": """SELECT COUNT(*) FROM (
            SELECT MEMBER_ID FROM TARGET.VW_ALL_MEMBERS
            GROUP BY MEMBER_ID HAVING COUNT(*) > 1)""",
        "missing or inconsistent latest members": """SELECT COUNT(*)
            FROM TARGET.VW_LATEST_MEMBERS S LEFT JOIN TARGET.VW_ALL_MEMBERS T
            ON S.MEMBER_ID = T.MEMBER_ID
            WHERE T.MEMBER_ID IS NULL OR T.COUNTRY IS DISTINCT FROM S.COUNTRY
            OR T.BATCH_DATE IS DISTINCT FROM S.BATCH_DATE""",
        "duplicate target redemptions": """SELECT COUNT(*) FROM (
            SELECT PARTNER, TXN_ID FROM TARGET.REDEMPTION_TRANSACTIONS
            GROUP BY PARTNER, TXN_ID HAVING COUNT(*) > 1)""",
        "missing or inconsistent latest redemptions": """SELECT COUNT(*)
            FROM STAGING.STG_REDEMPTIONS S LEFT JOIN TARGET.REDEMPTION_TRANSACTIONS T
            ON S.PARTNER = T.PARTNER AND S.TXN_ID = T.TXN_ID
            WHERE T.TXN_ID IS NULL OR T.FEED_DATE <> S.FEED_DATE
            OR T.MILES_REDEEMED <> S.MILES_REDEEMED OR T.STATUS <> S.STATUS""",
    }
    with conn.cursor() as cursor:
        for table in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            LOGGER.info("%s: %s records", table, cursor.fetchone()[0])
        for name, query in checks.items():
            cursor.execute(query)
            count = cursor.fetchone()[0]
            if count:
                raise RuntimeError(f"Verification failed: {name} ({count})")


def run_pipeline():
    members = source_files(MEMBER_PATTERN)
    redemptions = source_files(REDEMPTION_PATTERN)
    LOGGER.info("SkyPoints pipeline started")
    with get_connection() as conn:
        try:
            for filename in SQL_FILES[:2]:
                execute_sql_file(conn, filename)
            upload_files(conn, members, MEMBER_STAGE)
            upload_files(conn, redemptions, REDEMPTION_STAGE)
            execute_sql_file(conn, SQL_FILES[2])
            verify_loaded_files(conn, members, redemptions)
            for filename in SQL_FILES[3:]:
                execute_sql_file(conn, filename)
            verify_results(conn)
        except Exception:
            try:
                conn.rollback()
            except Error:
                LOGGER.exception("Rollback failed")
            raise
    LOGGER.info("Pipeline completed successfully")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[logging.FileHandler(BASE_DIR / "pipeline.log", encoding="utf-8"),
                  logging.StreamHandler()],
    )
    try:
        run_pipeline()
    except (Error, ValueError) as exc:
        LOGGER.error("%s", explain_error(exc))
        return 1
    except Exception:
        LOGGER.exception("Pipeline failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
