"""Das Skript im Workflow ist dieselbe Datei wie client/veroeffentlichen.py, und der Workflow haelt die Regeln ein."""
import re
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
YML = (WURZEL / ".github/workflows/veroeffentlichen.yml").read_text(encoding="utf-8")


class Einbettung(unittest.TestCase):
    def test_skript_gleich(self):
        m = re.search(r"python3 -I - \S+ <<'PROJEKT_HOST_SKRIPT'\n(.*?)\n {10}PROJEKT_HOST_SKRIPT\n", YML, re.S)
        self.assertIsNotNone(m)
        eingebettet = "\n".join(z[10:] if z.strip() else "" for z in m.group(1).split("\n")) + "\n"
        self.assertEqual(eingebettet, (WURZEL / "client/veroeffentlichen.py").read_text(encoding="utf-8"))

    def test_nur_checkout_ueber_kennung(self):
        uses = re.findall(r"^\s*(?:- )?uses:\s*(\S+)", YML, re.M)
        self.assertEqual(len(uses), 1)
        self.assertRegex(uses[0], r"^actions/checkout@[0-9a-f]{40}$")

    def test_keine_geheimnisse_und_enge_rechte(self):
        self.assertNotIn("secrets.", YML)
        self.assertIn("permissions: {}", YML)
        self.assertIn("persist-credentials: false", YML)
        rechte = re.search(r"    permissions:\n((?:      .+\n)+)", YML).group(1)
        self.assertEqual(sorted(z.strip() for z in rechte.strip().split("\n")), ["contents: read", "id-token: write"])

    def test_keine_eingabe_im_skriptteil(self):
        # Eingaben gehen nur ueber env in das Skript, nie direkt in die Shell-Zeile.
        lauf = YML.split("run: |", 1)[1]
        self.assertNotIn("${{", lauf)


if __name__ == "__main__":
    unittest.main()
