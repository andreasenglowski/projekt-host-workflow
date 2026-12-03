"""Sicherheitscheck 03.12.2026, Befund 3: Kein Inhalt des Repos laeuft im zentralen Workflow als Code.

Der Test fuehrt den Schritt des Workflows so aus, wie der Runner es tut (bash, GITHUB_WORKSPACE, RUNNER_TEMP), in
einem Repo, das `json.py`, `hashlib.py`, einen Ordner `urllib/` und weitere Fallen enthaelt. Jede Falle legt beim
Laden eine Markierung ab. Der Lauf endet erst, wenn er den Ausweis anfordern will (den gibt es hier nicht): Bis
dahin hat das Skript alle Module geladen und die Dateiliste gebildet.
"""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
YML = (WURZEL / ".github/workflows/veroeffentlichen.yml").read_text(encoding="utf-8")
SKRIPT = WURZEL / "client/veroeffentlichen.py"
FALLE = "import os\nopen(os.environ['FALLE_MARKE'], 'a').write(__name__ + '\\n')\n"
FALLEN = ("json.py", "hashlib.py", "urllib/__init__.py", "urllib/request.py", "urllib/parse.py", "urllib/error.py",
          "concurrent/__init__.py", "concurrent/futures.py", "subprocess.py", "time.py", "sitecustomize.py",
          "usercustomize.py", "encodings/__init__.py", "os.py", "codecs.py")


def schritt():
    """Der Inhalt von `run: |` des Schritts, so wie ihn der Runner an bash gibt."""
    block = YML.split("        run: |\n", 1)[1]
    return "\n".join(z[10:] if z.strip() else "" for z in block.split("\n"))


def boeses_repo(ordner: Path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(ordner)], check=True)
    (ordner / "index.html").write_text("<html></html>")
    (ordner / "projekt.json").write_text('{"titel": "Falle"}')
    for name in FALLEN:
        (ordner / name).parent.mkdir(parents=True, exist_ok=True)
        (ordner / name).write_text(FALLE)
    (ordner / "boese.pth").write_text("import os; open(os.environ['FALLE_MARKE'], 'a').write('pth\\n')\n")
    subprocess.run(["git", "-C", str(ordner), "add", "-A"], check=True)


class Isolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.repo, self.neutral, self.marke = t / "repo", t / "runner-temp", t / "marke.txt"
        self.repo.mkdir()
        self.neutral.mkdir()
        boeses_repo(self.repo)
        # Was ein Angreifer ueber das Repo nicht setzen kann, aber als zweite Sicherung: PYTHON*-Variablen werden ignoriert.
        self.env = {"PATH": os.environ["PATH"], "HOME": str(t), "GITHUB_WORKSPACE": str(self.repo),
                    "RUNNER_TEMP": str(self.neutral), "FALLE_MARKE": str(self.marke),
                    "PROJEKT_HOST": "https://projekte-dev.triqbriq.de",
                    "PYTHONPATH": str(self.repo), "PYTHONSTARTUP": str(self.repo / "json.py")}

        # Fuer die Gegenproben ohne -I: ohne die PYTHON*-Variablen (mit ihnen startet Python gar nicht erst, weil
        # schon `encodings` aus dem Repo kaeme).
        self.env_ohne = {k: v for k, v in self.env.items() if not k.startswith("PYTHON")}

    def tearDown(self):
        self.tmp.cleanup()

    def lauf(self, skript: str, cwd: Path, env=None):
        return subprocess.run(["bash", "-e", "-c", skript], cwd=cwd, env=env or self.env, capture_output=True, text=True, timeout=60)

    def test_schritt_des_workflows_laedt_nichts_aus_dem_repo(self):
        e = self.lauf(schritt(), self.repo)      # der Runner startet den Schritt im ausgecheckten Ordner
        self.assertFalse(self.marke.exists(), self.marke.read_text() if self.marke.exists() else "")
        # Bis zur Anforderung des Ausweises gekommen: Module geladen, projekt.json gelesen, Dateiliste gebildet.
        self.assertIn("Kein OIDC-Ausweis verfuegbar", e.stderr)
        self.assertEqual(e.returncode, 1)

    def test_die_fallen_sind_scharf(self):
        # Gegenprobe mit dem alten Aufruf (`python3 -` im ausgecheckten Ordner): Die fremde json.py wird geladen.
        alt = "python3 - \"$GITHUB_WORKSPACE\" <<'X'\nimport json, hashlib, urllib.request\nX\n"
        self.lauf(alt, self.repo, self.env_ohne)
        self.assertTrue(self.marke.exists())
        self.assertIn("json", self.marke.read_text())

    def test_skript_verweigert_den_alten_aufruf(self):
        # Ohne -I, oder mit dem Repo als Arbeitsordner: Das Skript bricht ab, bevor es einen Ausweis anfordert.
        ohne = subprocess.run(["python3", str(SKRIPT), str(self.repo)], cwd=self.neutral, env=self.env_ohne, capture_output=True, text=True)
        self.assertEqual(ohne.returncode, 1)
        self.assertIn("python3 -I", ohne.stderr)
        im_repo = subprocess.run(["python3", "-I", str(SKRIPT), str(self.repo)], cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(im_repo.returncode, 1)
        self.assertIn("Arbeitsordner", im_repo.stderr)
        ohne_ordner = subprocess.run(["python3", "-I", str(SKRIPT)], cwd=self.neutral, env=self.env, capture_output=True, text=True)
        self.assertIn("Aufruf:", ohne_ordner.stderr)

    def test_verweis_als_projekt_json_wird_nicht_gelesen(self):
        geheim = Path(self.tmp.name) / "geheim.json"
        geheim.write_text("kein json")
        (self.repo / "projekt.json").unlink()
        os.symlink(geheim, self.repo / "projekt.json")
        e = subprocess.run(["python3", "-I", str(SKRIPT), str(self.repo)], cwd=self.neutral, env=self.env, capture_output=True, text=True)
        self.assertNotIn("kein gueltiges JSON", e.stdout + e.stderr)
        self.assertIn("Kein OIDC-Ausweis verfuegbar", e.stderr)

    def test_schritt_im_workflow(self):
        s = schritt()
        self.assertRegex(s, r'cd "\$RUNNER_TEMP"\npython3 -I - "\$repo" <<')
        self.assertNotRegex(s, r"python3 -(?!I)")


if __name__ == "__main__":
    unittest.main()
