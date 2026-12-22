"""Load the raw DVF files into Snowflake (DVF_IDF.RAW.GEO_DVF), as text.

Mirrors what DuckDB does locally (read every CSV with all columns as text):
the files are uploaded to an internal stage with PUT, then loaded with one
COPY INTO. The table is rebuilt from scratch on every run, so re-running the
script never duplicates rows. Typing and cleaning stay in dbt (staging).

Connection settings come from the same environment variables as the dbt
`snowflake` target (see profiles.yml); authentication is key-pair only.
"""

from __future__ import annotations

import csv
import gzip
import logging
import os
import sys
import time
from pathlib import Path

import snowflake.connector
from cryptography.hazmat.primitives import serialization

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "geo_dvf"
TABLE = "raw.geo_dvf"
STAGE = "raw.dvf_files"

log = logging.getLogger("load_snowflake")


def connect() -> snowflake.connector.SnowflakeConnection:
    key_path = Path(os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"])
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key=key.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
        role=os.environ.get("SNOWFLAKE_ROLE", "DVF_TRANSFORMER"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "DVF_WH"),
        database=os.environ.get("SNOWFLAKE_DATABASE", "DVF_IDF"),
    )


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("snowflake.connector").setLevel(logging.WARNING)
    files = sorted(RAW_DIR.glob("*.csv.gz"))
    if not files:
        log.error("no file in %s: run scripts/download_dvf.py first", RAW_DIR)
        return 1

    # Every yearly file has the same header; it defines the raw table.
    with gzip.open(files[0], "rt", encoding="utf-8") as f:
        header = next(csv.reader(f))
    columns = ",\n    ".join(f"{name} varchar" for name in header)
    selected = ", ".join(f"${i}" for i in range(1, len(header) + 1))

    started = time.perf_counter()
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"create or replace table {TABLE} (\n    {columns},\n    filename varchar\n)")
        cur.execute(
            f"create or replace stage {STAGE} file_format = ("
            "type = csv, skip_header = 1, field_optionally_enclosed_by = '\"', "
            "compression = gzip, empty_field_as_null = true, encoding = 'UTF8')"
        )
        for path in files:
            cur.execute(
                f"put 'file://{path.as_posix()}' @{STAGE} auto_compress = false overwrite = true"
            )
        log.info("uploaded %s files to @%s", len(files), STAGE)

        cur.execute(
            f"copy into {TABLE} from (select {selected}, metadata$filename from @{STAGE}) "
            "on_error = abort_statement"
        )
        loaded = sum(row[3] for row in cur.fetchall())  # rows_loaded per file
        cur.execute(f"select count(*) from {TABLE}")
        (in_table,) = cur.fetchone()

    log.info(
        "loaded %s rows (%s in table) in %.1f s", loaded, in_table, time.perf_counter() - started
    )
    return 0 if loaded == in_table else 1


if __name__ == "__main__":
    sys.exit(main())
