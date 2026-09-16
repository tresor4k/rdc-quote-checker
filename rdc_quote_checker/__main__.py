"""Entry point: `python -m rdc_quote_checker [--selftest|--version]`."""

from __future__ import annotations

import argparse
import sys

from . import APP_NAME, __version__
from .data import DataError, DataStore


def run_selftest() -> int:
    """Load and validate every embedded document. Returns a process exit code."""
    try:
        store = DataStore()
        counts = store.selftest()
    except DataError as exc:
        sys.stderr.write("SELFTEST FAILED: %s\n" % exc)
        return 1
    sys.stdout.write(
        "%s %s selftest OK\n"
        "  data dir: %s\n"
        "  edition: %s (generated %s)\n"
        "  %d states x %d procedures = %d reference bands\n"
        "  %d Medicaid CDT codes (%d JSON files with index)\n"
        "  %d Medicaid Fee Index 2026 rows\n"
        % (
            APP_NAME,
            __version__,
            store.data_dir,
            store.edition(),
            store.meta().get("generated_at"),
            counts["states"],
            counts["procedures"],
            counts["bands"],
            counts["medicaid_codes"],
            counts["medicaid_files"],
            counts["fee_index_rows"],
        )
    )
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="rdc_quote_checker", description=APP_NAME)
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="load and validate the embedded data set, then exit",
    )
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()

    from .ui import launch  # imported late so --selftest works headless

    return launch()


if __name__ == "__main__":
    sys.exit(main())
