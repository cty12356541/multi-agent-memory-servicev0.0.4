import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app


def main() -> None:
    payload = json.dumps(app.openapi(), ensure_ascii=True, indent=2)
    output_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(payload, encoding="utf-8")
        return
    print(payload)


if __name__ == "__main__":
    main()
