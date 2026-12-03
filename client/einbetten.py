"""Uebernimmt client/veroeffentlichen.py in den Workflow (zwischen den Marken PROJEKT_HOST_SKRIPT)."""
import re
from pathlib import Path

W = Path(__file__).resolve().parent.parent
yml = W / ".github/workflows/veroeffentlichen.yml"
skript = (W / "client/veroeffentlichen.py").read_text(encoding="utf-8").rstrip("\n").split("\n")
block = "\n".join(("          " + z) if z else "" for z in skript)
alt = yml.read_text(encoding="utf-8")
neu = re.sub(r"(python3 -I - \S+ <<'PROJEKT_HOST_SKRIPT'\n).*?(\n {10}PROJEKT_HOST_SKRIPT\n)", lambda m: m.group(1) + block + m.group(2), alt, flags=re.S)
yml.write_text(neu, encoding="utf-8")
print("unveraendert" if neu == alt else "Workflow aktualisiert")
