"""Entry point for EVA ONLY — 3D Tokyo-3 Action × Galgame Story."""

import sys
from pathlib import Path

# Ensure project root is importable
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.game import EvaGameApp


def main() -> None:
    app = EvaGameApp()
    app.run()


if __name__ == "__main__":
    main()
