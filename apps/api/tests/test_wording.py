import re
from pathlib import Path

# CLAUDE.md: never claim tests, certificates or seals (the quality score is our own
# assessment). Customer-facing texts in templates and demo data are checked here;
# the storefront texts in tests/i18n.test.ts.
FORBIDDEN = re.compile(
    r"geprüft|geprueft|getestet|zertifiziert|unabhängig|testsieger|siegel|tüv", re.I
)
ROOT = Path(__file__).resolve().parent.parent


def test_templates_and_demo_data_never_use_forbidden_claim_words():
    files = [*ROOT.glob("*/templates/**/*.html"), *ROOT.glob("*/templates/**/*.txt")]
    files.append(ROOT / "catalog/management/commands/seed_demo.py")
    assert len(files) > 10
    hits = [
        f"{f.relative_to(ROOT)}: {m.group(0)}"
        for f in files
        for m in FORBIDDEN.finditer(f.read_text())
    ]
    assert hits == []
