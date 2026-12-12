import pytest
from src.connection import get_connection


@pytest.fixture(scope="session")
def conn():
    connection = get_connection()
    yield connection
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
        SELECT DOB, AGE, CURRENT_DATE()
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
        SELECT STALE_MEMBER
        FROM TARGET.VW_ALL_MEMBERS
    """)
    assert len(result) == 5
    assert all(row[0] == 'Y' for row in result)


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