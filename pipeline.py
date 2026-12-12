import logging
import re
from pathlib import Path
from connection import get_connection


BASE_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = BASE_DIR / "sql"
DATA_DIR = BASE_DIR / "data"


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(BASE_DIR / "pipeline.log"),
        logging.StreamHandler()
    ]
)


SQL_FILES = [
    "02_raw_tables.sql",
    "03_data_loading.sql",
    "04_validations.sql",
    "05_staging.sql",
    "06_country_transformations.sql",
    "07_json_processing.sql"
]


def execute_sql_file(conn, filename):

    logging.info("Executing %s", filename)

    with open(SQL_DIR / filename, encoding="utf-8-sig") as file:

        for cursor in conn.execute_stream(
            file, remove_comments=True
        ):
            try:
                logging.info("Query ID: %s", cursor.sfqid)
            finally:
                cursor.close()

    logging.info("Completed %s", filename)


def upload_files(conn, pattern, stage):

    with conn.cursor() as cursor:

        cursor.execute(f"LIST @{stage}")

        existing_files = {
            row[0].split("/")[-1].removesuffix(".gz")
            for row in cursor.fetchall()
        }

        for file in sorted(DATA_DIR.iterdir()):

            if not file.is_file():
                continue

            if not re.fullmatch(pattern, file.name):
                continue

            if file.name in existing_files:
                logging.info("Already staged: %s", file.name)
                continue

            logging.info("Uploading %s", file.name)

            with file.open("rb") as stream:
                cursor.execute(
                    f"PUT file:///{file.name} @{stage} "
                    "AUTO_COMPRESS=FALSE OVERWRITE=FALSE",
                    file_stream=stream
                )

            logging.info("Upload result: %s", cursor.fetchall())


def verify_results(conn):

    tables = [
        "RAW.RAW_MEMBERS",
        "STAGING.STG_MEMBERS",
        "TARGET.VW_ALL_MEMBERS",
        "RAW.RAW_REDEMPTIONS",
        "TARGET.REDEMPTION_TRANSACTIONS",
        "AUDIT.REJECTED_MEMBERS",
        "AUDIT.REJECTED_REDEMPTIONS"
    ]

    with conn.cursor() as cursor:

        for table in tables:

            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]

            logging.info("%s: %s records", table, count)


def run_pipeline():

    logging.info("SkyPoints pipeline started")

    with get_connection() as conn:

        try:

            # Create raw tables and stages if needed
            execute_sql_file(conn, SQL_FILES[0])

            # Upload daily source files
            upload_files(
                conn,
                r"members_\d{8}\.txt",
                "SKYPOINTS_DB.RAW.MEMBER_STAGE"
            )

            upload_files(
                conn,
                r"redemptions_\d{8}\.json",
                "SKYPOINTS_DB.RAW.REDEMPTION_STAGE"
            )

            # Execute ETL scripts sequentially
            for filename in SQL_FILES[1:]:
                execute_sql_file(conn, filename)

            verify_results(conn)

            logging.info("Pipeline completed successfully")

        except Exception:
            logging.exception("Pipeline failed")
            conn.rollback()
            raise


if __name__ == "__main__":
    run_pipeline()