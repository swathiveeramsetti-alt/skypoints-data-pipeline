import snowflake.connector
from getpass import getpass


def get_connection():

    account = input("Snowflake account identifier: ").strip()
    username = input("Snowflake username: ").strip()
    password = getpass("Snowflake password: ")
    passcode = getpass("MFA code (Enter if using push): ")

    config = {
        "account": account,
        "user": username,
        "password": password,
        "authenticator": "username_password_mfa",
        "warehouse": "SKYPOINTS_WH",
        "database": "SKYPOINTS_DB",
        "schema": "RAW",
        "role": "SYSADMIN"
    }

    if passcode:
        config["passcode"] = passcode

    return snowflake.connector.connect(**config)


if __name__ == "__main__":

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT CURRENT_VERSION()")
            print("Snowflake connected successfully!")
            print("Version:", cursor.fetchone()[0])