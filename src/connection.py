"""Interactive authentication; never store passwords or MFA codes."""
import os
from getpass import getpass
import snowflake.connector
from snowflake.connector.errors import Error


def build_config():
    account = os.getenv("SNOWFLAKE_ACCOUNT") or input("Snowflake account identifier: ")
    user = os.getenv("SNOWFLAKE_USER") or input("Snowflake login username: ")
    account, user = account.strip(), user.strip()
    if not account or not user:
        raise ValueError("Account identifier and login username are required.")
    if "://" in account or "/" in account or account.lower().endswith(".snowflakecomputing.com"):
        raise ValueError("Enter the account identifier, not a URL or hostname.")
    mode = os.getenv("SNOWFLAKE_AUTHENTICATOR") or input(
        "Login method [1] Snowflake password + MFA (default), [2] Browser SSO, "
        "[3] Snowflake password (if policy permits): "
    )
    mode = mode.strip().lower()
    mode = {"": "username_password_mfa", "1": "username_password_mfa",
            "2": "externalbrowser", "3": "snowflake"}.get(mode, mode)
    if mode not in {"username_password_mfa", "externalbrowser", "snowflake"}:
        raise ValueError("Unsupported login method.")
    config = {"account": account, "user": user, "authenticator": mode,
              "login_timeout": 120}
    if mode != "externalbrowser":
        password = getpass("Snowflake password (hidden): ")
        if not password:
            raise ValueError("Password cannot be empty.")
        config["password"] = password
        if mode == "username_password_mfa":
            code = getpass("MFA passcode (Enter for configured push/cached MFA): ").strip()
            if code:
                config["passcode"] = code
    return config


def get_connection():
    # No project objects or role are required to test authentication.
    return snowflake.connector.connect(**build_config())


def explain_error(exc):
    if getattr(exc, "errno", None) == 390100:
        return ("Snowflake rejected authentication (390100). Verify the account identifier "
                "and LOGIN_NAME, then use the authentication method enabled for your account. "
                "For SSO use Browser SSO; for native login reset the Snowflake password if needed. "
                "Do not keep retrying an unverified password.")
    return str(exc)


def main():
    try:
        with get_connection() as conn, conn.cursor() as cursor:
            cursor.execute("SELECT CURRENT_VERSION(), CURRENT_USER(), CURRENT_ROLE(), "
                           "CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME()")
            version, user, role, account = cursor.fetchone()
            print("Snowflake connected successfully!")
            print(f"Version: {version} | User: {user} | Role: {role} | Account: {account}")
    except (Error, ValueError) as exc:
        print(explain_error(exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
