# skypoints-data-pipeline
End-to-End Airline Loyalty ETL Pipeline using Snowflake, SQL and Python
# SkyPoints Data Engineering Pipeline

## Project Overview

An end-to-end ETL pipeline developed for the Incubyte Data Engineer Technical Assessment. The pipeline processes airline loyalty member profiles and JSON mileage redemption transactions.

## Technology Stack

- Snowflake
- SQL
- Python
- Pytest
- Git and GitHub

## Features

- Flat file and JSON ingestion
- Raw, staging, target and audit layers
- Data quality validation
- Rejected record handling
- Age and stale member calculation
- Country-specific data distribution
- Latest-record-wins transformation
- Country migration handling
- JSON flattening and member joins
- Python pipeline orchestration
- Logging and exception handling
- Automated integration testing

## Execution Steps

1. Install Python and the dependencies from requirements.txt.
2. Execute sql/01_setup.sql in Snowflake.
3. Configure access to the Snowflake account.
4. Execute python src/pipeline.py using the configured virtual environment.
5. Execute python -m pytest tests/ -v -s.

## Scalability

The current implementation demonstrates the business requirements using sample datasets. Production-scale improvements include incremental processing, cloud storage, parallel ingestion, dynamic warehouse sizing and scheduled orchestration.

## AI Usage

ChatGPT was used for requirement analysis, architecture design, code generation, debugging and test preparation. Generated code requires developer review and execution-based verification.

## Security

Credentials are entered interactively and are not stored in the repository.