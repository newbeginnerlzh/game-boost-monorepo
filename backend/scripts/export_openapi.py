"""Export FastAPI OpenAPI schema to JSON for frontend TypeScript generation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Export OpenAPI schema JSON")
    parser.add_argument(
        "--output",
        default=str(BACKEND_DIR / "openapi.generated.json"),
        help="Output path for OpenAPI JSON file",
    )
    args = parser.parse_args()

    # Force development mode so openapi_url is enabled during offline export
    app = create_app(Settings(APP_ENV="development", DEBUG=False))
    schema = app.openapi()

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(schema, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Exported OpenAPI schema to {output_path}")


if __name__ == "__main__":
    main()
