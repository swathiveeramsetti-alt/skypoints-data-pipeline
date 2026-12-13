# SkyPoints Data Engineering Pipeline

End-to-end airline loyalty ETL using Snowflake, SQL and Python for the Incubyte Data Engineer Technical Assessment.

## Architecture

Local daily member text and redemption JSON feeds -> Snowflake internal stages -> RAW -> STAGING validation and transformation -> TARGET country tables and redemption transactions -> reporting views. Invalid parsed records go to AUDIT.

## Windows PowerShell quick start

Extract this repository into a new folder. Run the commands from the extracted repository root (the folder containing `src`, `sql`, `data` and `requirements.txt`). Python 3.11–3.14 is appropriate with a supported connector wheel; Python 3.12 is a conservative choice.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe src/connection.py
.\.venv\Scripts\python.exe src/pipeline.py
.\.venv\Scripts\python.exe -m pytest --run-integration -v -s
```

Use `py -0p` to see installed Python versions. If 3.12 is unavailable, use an installed supported version, e.g. `py -3.14`. Virtual environment activation is not required.

The offline suite does not contact Snowflake; live tests are skipped unless `--run-integration` is supplied. Run the pipeline before integration tests. The live tests assume only the supplied sample data in the project database. A second pipeline run with the same immutable input should preserve the logical results.

## Authentication

Sign in to the intended account in Snowsight first. Run in a worksheet:

```sql
SELECT CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME() AS ACCOUNT_IDENTIFIER,
       CURRENT_USER() AS USER_NAME, CURRENT_ROLE() AS ACTIVE_ROLE;
```

Use the returned account identifier (not the browser URL) and your actual login name. The user object name from CURRENT_USER may differ from LOGIN_NAME; check your sign-in details or ask the account admin to confirm LOGIN_NAME. Choose password + MFA for native login with MFA, browser SSO only if the account has an enabled SSO integration, or plain password only if permitted. Passwords and MFA codes are hidden as you type. A blank MFA passcode selects the configured push/cached flow where supported. Do not share passwords or codes, or store them in this project.

390100 is a server authentication rejection. Confirm the account, username and password, reset a native password if necessary via the sign-in page/admin, or use your organization's SSO if configured. Stop repeated attempts if credentials are not known. Browser login alone does not prove that native password authentication is permitted.

Optionally set only non-secret settings in PowerShell:
```powershell
$env:SNOWFLAKE_ACCOUNT = "ORG-ACCOUNT"
$env:SNOWFLAKE_USER = "your-login-name"
$env:SNOWFLAKE_AUTHENTICATOR = "username_password_mfa"
```

Login checks do not require the project warehouse or database. The ETL scripts use SYSADMIN and create/use SKYPOINTS_WH and SKYPOINTS_DB. The user must have that role and the requisite privileges; if not, ask an admin to configure access. Do not change authentication policies to make the script work.

## Execution order

| Step | File or action | Purpose |
|---|---|---|
| 1 | 01_setup.sql | Create warehouse, database, RAW, STAGING, TARGET, AUDIT |
| 2 | 02_raw_tables.sql | Create raw tables, stages and file formats |
| 3 | Python PUT | Upload daily member `.txt` and redemption `.txt`/`.json` files |
| 4 | 03_data_loading.sql | COPY all matching dated files into raw tables |
| 5 | 04_validations.sql | Parse member records, validate and record rejects |
| 6 | 05_staging.sql | Refresh clean member staging, normalize country, age and stale status |
| 7 | 06_country_transformations.sql | Latest-member view and transactional MERGE to five country tables |
| 8 | 07_json_processing.sql | Flatten/validate JSON, deduplicate, MERGE and create reporting views |
| 9 | Python verification | Log row counts and check duplicate/missing latest target keys |

The Python runner executes setup automatically. No manual execution of the SQL scripts is required. Do not run the old SQL scripts alongside these versions.

## Expected results for the supplied sample only

| Object | Expected rows |
|---|---:|
| RAW.RAW_MEMBERS | 6 |
| STAGING.STG_MEMBERS | 6 |
| TARGET.TABLE_INDIA | 0 |
| TARGET.TABLE_USA | 2 |
| TARGET.TABLE_CANADA | 1 |
| TARGET.TABLE_AUSTRALIA | 1 |
| TARGET.TABLE_PHILIPPINES | 1 |
| TARGET.VW_ALL_MEMBERS | 5 |
| RAW.RAW_REDEMPTIONS | 1 |
| STAGING.STG_REDEMPTIONS | 2 |
| TARGET.REDEMPTION_TRANSACTIONS | 2 |
| AUDIT.REJECTED_MEMBERS | 0 |
| AUDIT.REJECTED_REDEMPTIONS | 0 |

Ravi (223458) moves from India to USA in the January 16 batch. Elena (223457) has 12,000 completed miles and 5,000 pending miles. Age and stale status depend on CURRENT_DATE(). Verify in Snowsight:

```sql
USE ROLE SYSADMIN;
USE WAREHOUSE SKYPOINTS_WH;
USE DATABASE SKYPOINTS_DB;
SELECT COUNTRY, COUNT(*) FROM TARGET.VW_ALL_MEMBERS GROUP BY COUNTRY;
SELECT MEMBER_ID, MEMBER_NAME, COUNTRY, BATCH_DATE
FROM TARGET.VW_ALL_MEMBERS WHERE MEMBER_ID = '223458';
SELECT * FROM TARGET.VW_REDEMPTION_SUMMARY;
```

## Reruns, recovery and limitations

- Feed filenames are immutable. Do not replace a staged daily file with different contents under the same filename. Stages are retained, and standard COPY load history is used (its metadata retention is limited). Parsed views guard against duplicate physical raw rows for the same source filename and row number; this is not permanent exactly-once raw ingestion.
- The runner expects at least one nonempty source file of each feed type in the local data folder and verifies each has raw rows. It processes all matching staged historical files. Header-only feeds are not supported by this check.
- Existing database objects are reused; no automatic DROP or TRUNCATE is performed. Older partially executed versions may have stale audit/target rows, different table definitions or inconsistent COPY history. Inspect and back up existing data before any manual repair; preferably test in a clean, dedicated assessment database/account. Do not force reload or drop an existing database blindly.
- DDL and earlier successful steps can remain committed if later steps fail. The five country MERGEs share one transaction; the entire pipeline is not one atomic transaction.
- Member validations retain original assessment assumptions (optional post code, allowed country values and length checks); malformed JSON that cannot be parsed by Snowflake aborts COPY rather than producing a row-level audit record. The original assessment prompt was not attached to this review.
- For production, use persistent ingestion manifests/checksums, incremental processing, secure noninteractive authentication, least-privilege roles, scheduler, monitoring, and explicit schema evolution.

## Testing and security

Offline regression tests were run against Python 3.13.5 / Snowflake connector 4.2.0: 14 passed, 13 live tests skipped. The original uploaded virtual environment used connector 5.4.0 on Python 3.14; that environment and live Snowflake execution were not verified here. No credentials, virtual environment, logs or generated caches are included.

ChatGPT assisted with requirement analysis, architecture, code, review and testing. Live execution and comparison with the original assessment requirements are still required before submission.
