"""Download the raw DVF (Demandes de valeurs foncieres) files for Ile-de-France.

Source: "DVF geolocalisees" published by Etalab on data.gouv.fr
https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/
Licence: Licence Ouverte / Open Licence 2.0

One gzip CSV per (year, departement). Files already on disk are skipped,
so the script is safe to re-run.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
import urllib.request
from pathlib import Path

BASE_URL = "https://files.data.gouv.fr/geo-dvf/latest/csv/{year}/departements/{dep}.csv.gz"
IDF_DEPARTEMENTS = ["75", "77", "78", "91", "92", "93", "94", "95"]
DEFAULT_YEARS = [2021, 2022, 2023, 2024, 2025]

log = logging.getLogger("download_dvf")


def download(url: str, target: Path, retries: int = 3) -> int:
    """Download url to target atomically, return the number of bytes written."""
    tmp = target.with_suffix(target.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=120) as resp, open(tmp, "wb") as out:
                size = 0
                while chunk := resp.read(1 << 20):
                    out.write(chunk)
                    size += len(chunk)
            tmp.replace(target)
            return size
        except Exception as exc:  # network errors are retried
            log.warning("attempt %s/%s failed for %s: %s", attempt, retries, url, exc)
            time.sleep(2 * attempt)
    raise RuntimeError(f"could not download {url}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", nargs="+", type=int, default=DEFAULT_YEARS)
    parser.add_argument("--departements", nargs="+", default=IDF_DEPARTEMENTS)
    parser.add_argument("--out", type=Path, default=Path("data/raw/geo_dvf"))
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args.out.mkdir(parents=True, exist_ok=True)

    downloaded = skipped = 0
    for year in args.years:
        for dep in args.departements:
            target = args.out / f"dvf_{year}_{dep}.csv.gz"
            if target.exists() and target.stat().st_size > 0:
                skipped += 1
                continue
            size = download(BASE_URL.format(year=year, dep=dep), target)
            downloaded += 1
            log.info("downloaded %s (%.1f MB)", target.name, size / 1e6)
    log.info("done: %s downloaded, %s already present", downloaded, skipped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
