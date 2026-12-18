"""Export the backend-owned Admin collection descriptor.

Run from ``Backend/``:

    uv run python -m scripts.export_collection_contract
    uv run python -m scripts.export_collection_contract --check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.features.content.admin_contract import collection_contract_text

DOC_PATH = Path(__file__).resolve().parents[1] / "docs" / "content-collections.json"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export docs/content-collections.json from content declarations."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Fail instead of writing when the committed descriptor is stale.",
    )
    args = parser.parse_args()
    generated = collection_contract_text()
    if args.check:
        current = DOC_PATH.read_text() if DOC_PATH.exists() else ""
        if current != generated:
            print(
                "Content collection descriptor is stale. Run "
                "`uv run python -m scripts.export_collection_contract`.",
                file=sys.stderr,
            )
            return 1
        print("Content collection descriptor matches backend declarations.")
        return 0
    DOC_PATH.write_text(generated)
    print(f"Wrote {DOC_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
