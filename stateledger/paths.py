"""Keep installed package resources read-only and place runtime files outside site-packages."""
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
if (PACKAGE / "prompts").is_dir():
    PROMPTS = PACKAGE / "prompts"
    ROOT = Path.home() / ".stateledger"
else:
    ROOT = PACKAGE.parent
    PROMPTS = ROOT / "prompts"
