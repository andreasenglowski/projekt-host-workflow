# Zentraler Workflow des Projekt-Hosts

Wiederverwendbarer Workflow der IT. Projekt-Repos rufen ihn auf, er schickt den ausgecheckten Stand an den
Projekt-Host (`projekte.triqbriq.de`). Wird ein eigenes, oeffentliches Repo der IT.

- **Keine Geheimnisse.** Der Lauf weist sich mit dem OIDC-Ausweis von GitHub aus.
- **Keine Actions von Dritten.** Nur das Auschecken von GitHub, ueber die Commit-Kennung verankert.
- **Aufruf nur ueber die Commit-Kennung**, nie ueber Tag oder Zweig. Der Host nimmt nur Laeufe aus freigegebenen
  Kennungen an (`job_workflow_sha` im Ausweis). Ein Commit hier wirkt also erst, wenn die IT seine Kennung im Host
  freigibt und die Aufrufzeile in den Projekt-Repos umstellt.
- Der Host ist auf `projekte.triqbriq.de` und `projekte-dev.triqbriq.de` beschraenkt.
- **Kein Code aus dem Projekt-Repo.** Das Skript laeuft mit `python3 -I` aus einem neutralen Ordner des Runners,
  der Ordner des ausgecheckten Repos kommt nur als Argument. Dateien des Repos werden nur gelesen.

```yaml
jobs:
  host:
    permissions:
      contents: read
      id-token: write
    uses: <konto>/projekt-host-workflow/.github/workflows/veroeffentlichen.yml@<Commit-Kennung, 40 Zeichen>
```

| Datei | Inhalt |
|---|---|
| `.github/workflows/veroeffentlichen.yml` | der Workflow, das Skript ist eingebettet |
| `client/veroeffentlichen.py` | dasselbe Skript als Datei, fuer Tests und den lokalen Durchlauf des Hosts |
| `tests/test_einbettung.py` | haelt beide gleich und prueft die Regeln oben |
| `tests/test_isolation.py` | fuehrt den Schritt des Workflows in einem Repo mit `json.py`, `hashlib.py`, `urllib/` aus: nichts davon wird geladen |

Lokal: `python3 -I client/veroeffentlichen.py <ordner>` aus einem Ordner ausserhalb des Repos.

Aenderung am Skript: `client/veroeffentlichen.py` aendern, `python3 client/einbetten.py`, dann
`python3 -m unittest discover -s tests`.
