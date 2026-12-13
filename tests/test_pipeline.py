import pytest
from src.connection import get_connection

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session")
def conn():
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("USE ROLE SYSADMIN")
            cursor.execute("USE WAREHOUSE SKYPOINTS_WH")
            cursor.execute("USE DATABASE SKYPOINTS_DB")
        yield connection
    finally:
        connection.close()


def fetch(conn, query):
    with conn.cursor() as cursor:
        cursor.execute(query)
        return cursor.fetchall()


def test_member_count(conn):
    result = fetch(conn, """
        SELECT COUNT(*)
        FROM TARGET.VW_ALL_MEMBERS
    """)
    assert result[0][0] == 5


def test_duplicate_members(conn):
    result = fetch(conn, """
        SELECT MEMBER_ID
        FROM TARGET.VW_ALL_MEMBERS
        GROUP BY MEMBER_ID
        HAVING COUNT(*) > 1
    """)
    assert len(result) == 0


def test_country_migration(conn):
    result = fetch(conn, """
        SELECT COUNTRY
        FROM TARGET.VW_ALL_MEMBERS
        WHERE MEMBER_ID = '223458'
    """)
    assert result == [('USA',)]


def test_age_calculation(conn):
    result = fetch(conn, """
        SELECT BIRTH_DATE, AGE, CURRENT_DATE()
        FROM TARGET.VW_ALL_MEMBERS
    """)

    assert len(result) == 5

    for dob, age, today in result:
        expected = today.year - dob.year
        expected -= (
            (today.month, today.day)
            < (dob.month, dob.day)
        )
        assert age == expected


def test_stale_members(conn):
    result = fetch(conn, """
        SELECT FLIGHT_DT, STALE_MEMBER, CURRENT_DATE()
        FROM TARGET.VW_ALL_MEMBERS
    """)
    assert len(result) == 5
    assert all(flag == (None if flight is None else 'Y' if (today - flight).days > 90 else 'N')
               for flight, flag, today in result)


def test_json_transactions(conn):
    result = fetch(conn, """
        SELECT COUNT(*)
        FROM TARGET.REDEMPTION_TRANSACTIONS
    """)
    assert result[0][0] == 2


def test_redemption_miles(conn):
    result = fetch(conn, """
        SELECT SUM(MILES_REDEEMED)
        FROM TARGET.REDEMPTION_TRANSACTIONS
        WHERE STATUS = 'COMPLETED'
    """)
    assert result[0][0] == 12000


def test_member_redemption_join(conn):
    result = fetch(conn, """
        SELECT MEMBER_NAME, TXN_ID
        FROM TARGET.VW_MEMBER_REDEMPTIONS
        ORDER BY TXN_ID
    """)
    assert result == [
        ('Elena', 'RX10091'),
        ('Elena', 'RX10092')
    ]


def test_rejected_records(conn):
    result = fetch(conn, """
        SELECT COUNT(*)
        FROM AUDIT.REJECTED_MEMBERS
    """)
    assert result[0][0] == 0

def test_invalid_member(conn):
    from uuid import uuid4

    filename = f"test_{uuid4().hex}.txt"

    with conn.cursor() as cursor:
        cursor.execute("BEGIN TRANSACTION")

        try:
            cursor.execute("""
                INSERT INTO RAW.RAW_MEMBERS
                VALUES (%s, %s, 1, CURRENT_TIMESTAMP())
            """, (
                "|D|TestUser||20101012|20121013|GLD|Sam|CA|USA|03051985|A",
                filename
            ))

            cursor.execute("""
                SELECT REJECTION_REASON
                FROM STAGING.VW_VALIDATED_MEMBERS
                WHERE SOURCE_FILE = %s
            """, (filename,))

            assert cursor.fetchone()[0] == "Missing member ID"

        finally:
            cursor.execute("ROLLBACK")
def test_both_member_batches(conn):
    result = fetch(conn, """
        SELECT BATCH_DATE, COUNT(*) FROM STAGING.STG_MEMBERS
        GROUP BY BATCH_DATE ORDER BY BATCH_DATE
    """)
    assert [(str(date), n) for date, n in result] == [
        ("2024-01-15", 5), ("2024-01-16", 1)
    ]


def test_country_counts(conn):
    assert fetch(conn, """
        SELECT COUNTRY, COUNT(*) FROM TARGET.VW_ALL_MEMBERS
        GROUP BY COUNTRY ORDER BY COUNTRY
    """) == [('AUS', 1), ('CAN', 1), ('PHL', 1), ('USA', 2)]


def test_no_rejected_redemptions(conn):
    assert fetch(conn, "SELECT COUNT(*) FROM AUDIT.REJECTED_REDEMPTIONS") == [(0,)]
