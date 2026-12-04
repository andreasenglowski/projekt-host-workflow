"""Schickt den ausgecheckten Stand an den Projekt-Host (Schnittstellenvertrag 0.8, Abschnitt 3).

    python3 -I veroeffentlichen.py <ordner des ausgecheckten Repos>

Laeuft im zentralen Workflow der IT. Nur Standardbibliothek, keine Geheimnisse: Der Lauf weist sich mit dem
OIDC-Ausweis von GitHub aus. Dieselbe Datei steht eingebettet in .github/workflows/veroeffentlichen.yml
(ein Test haelt beide gleich).

Aus dem Repo wird nichts ausgefuehrt und nichts als Code geladen (Sicherheitscheck 03.12.2026, Befund 3): Der
Workflow startet das Skript mit `python3 -I` aus einem neutralen Ordner, der Ordner des Repos kommt nur als
Argument. Eine `json.py` oder ein Ordner `urllib/` im Repo wuerde sonst statt der Standardbibliothek geladen, in
einem Lauf, der den Ausweis anfordern darf. Das Skript prueft das beim Start selbst und bricht sonst ab.
Dateien des Repos werden nur gelesen: Dateiliste ueber `git ls-files`, Inhalte als Bytes, `projekt.json` als JSON.
Verweise (Symlinks) werden uebersprungen.
"""
import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ERLAUBTE_HOSTS = ("https://projekte.triqbriq.de", "https://projekte-dev.triqbriq.de")
PARALLEL = 8


def anfrage(methode, adresse, token=None, json_rumpf=None, daten=None, zeit=120):
    kopf = {"User-Agent": "projekt-host-workflow"}
    if token:
        kopf["Authorization"] = "Bearer " + token
    if json_rumpf is not None:
        daten = json.dumps(json_rumpf).encode()
        kopf["Content-Type"] = "application/json"
    elif daten is not None:
        kopf["Content-Type"] = "application/octet-stream"
    try:
        with urllib.request.urlopen(urllib.request.Request(adresse, data=daten, method=methode, headers=kopf), timeout=zeit) as a:
            return a.status, json.loads(a.read() or b"{}")
    except urllib.error.HTTPError as e:
        roh = e.read()
        try:
            return e.code, json.loads(roh)
        except ValueError:
            return e.code, {"meldung": roh[:300].decode("utf-8", "replace")}


def dateiliste(ordner):
    aus = subprocess.run(["git", "-C", ordner, "ls-files", "-z"], capture_output=True, check=True).stdout.decode("utf-8")
    liste = []
    for pfad in sorted(p for p in aus.split("\0") if p):
        voll = os.path.join(ordner, pfad)
        if not os.path.isfile(voll) or os.path.islink(voll):
            continue
        summe = hashlib.sha256()
        with open(voll, "rb") as f:
            for stueck in iter(lambda: f.read(1 << 20), b""):
                summe.update(stueck)
        liste.append({"pfad": pfad, "sha256": summe.hexdigest(), "groesse": os.path.getsize(voll)})
    return liste


def ausweis(host):
    adresse, token = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"), os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not adresse or not token:
        raise SystemExit("Kein OIDC-Ausweis verfuegbar. Der aufrufende Workflow braucht 'permissions: id-token: write'.")
    trenner = "&" if "?" in adresse else "?"
    status, antwort = anfrage("GET", adresse + trenner + "audience=" + urllib.parse.quote(host, safe=""), token=token)
    if status != 200 or not antwort.get("value"):
        raise SystemExit(f"GitHub hat keinen Ausweis ausgestellt (Status {status}).")
    return antwort["value"]


def befunde(titel, liste):
    if not liste:
        return []
    zeilen = [f"\n**{titel}**\n"]
    for b in liste:
        if isinstance(b, dict):
            ort = " ".join(x for x in (b.get("datei", ""), b.get("stelle", "")) if x)
            zeilen.append(f"- `{b.get('regel', '')}` {ort + ': ' if ort else ''}{b.get('meldung', '')}")
        else:
            zeilen.append(f"- {b}")
    return zeilen


def bericht(zeilen):
    text = "\n".join(zeilen) + "\n"
    print(text)
    ziel = os.environ.get("GITHUB_STEP_SUMMARY")
    if ziel:
        with open(ziel, "a", encoding="utf-8") as f:
            f.write(text)


def hochladen(host, upload, token, ordner, pfad):
    with open(os.path.join(ordner, pfad), "rb") as f:
        daten = f.read()
    adresse = f"{host}/_host/v1/upload/{upload}/datei?pfad={urllib.parse.quote(pfad, safe='')}"
    letzter = None
    for versuch in range(3):
        try:
            status, antwort = anfrage("PUT", adresse, token=token, daten=daten, zeit=600)
        except OSError as e:
            status, antwort = 0, {"meldung": type(e).__name__}
        if status == 200:
            return None
        letzter = f"{pfad}: Status {status} {antwort.get('meldung', '')}"
        if 400 <= status < 500 and status != 429:
            break
        time.sleep(2 * (versuch + 1))
    return letzter


def nichts_aus_dem_repo(ordner):
    """Bricht ab, wenn Python Module aus dem Ordner des Repos laden koennte oder schon geladen hat."""
    repo = os.path.realpath(ordner)

    def darin(pfad):
        echt = os.path.realpath(pfad or os.getcwd())
        return echt == repo or echt.startswith(repo + os.sep)

    if not sys.flags.isolated:
        raise SystemExit("Dieses Skript laeuft nur mit 'python3 -I' (kein Code aus dem Repo, Sicherheitscheck Befund 3).")
    if darin(os.getcwd()) or any(darin(p) for p in sys.path):
        raise SystemExit("Der Ordner des Repos darf weder Arbeitsordner noch Suchpfad von Python sein.")
    geladen = sorted(n for n, m in list(sys.modules.items()) if getattr(m, "__file__", None) and darin(m.__file__))
    if geladen:
        raise SystemExit("Module aus dem Repo geladen: " + ", ".join(geladen[:5]))


def main():
    host = (os.environ.get("PROJEKT_HOST") or ERLAUBTE_HOSTS[0]).rstrip("/")
    if host not in ERLAUBTE_HOSTS and os.environ.get("PROJEKT_HOST_LOKAL") != host:
        raise SystemExit(f"Unbekannter Host {host}. Erlaubt: {', '.join(ERLAUBTE_HOSTS)}")
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        raise SystemExit("Aufruf: python3 -I veroeffentlichen.py <ordner des ausgecheckten Repos>")
    ordner = os.path.realpath(sys.argv[1])
    nichts_aus_dem_repo(ordner)
    start = time.time()

    projekt = None
    datei = os.path.join(ordner, "projekt.json")
    if os.path.isfile(datei) and not os.path.islink(datei):
        try:
            with open(datei, encoding="utf-8") as f:
                projekt = json.load(f)
        except ValueError as e:
            bericht(["## Nicht veroeffentlicht", f"`projekt.json` ist kein gueltiges JSON: {e}"])
            return 1
    dateien = dateiliste(ordner)

    status, a = anfrage("POST", host + "/_host/v1/anmelden", token=ausweis(host), json_rumpf={"projekt": projekt, "dateien": dateien})
    if a.get("spur") == "anwendung":
        bericht(["## Als Anwendung erkannt", a.get("meldung", "")])
        return 0
    if status != 200:
        bericht(["## Nicht veroeffentlicht", a.get("meldung", f"Der Host antwortet mit Status {status}."),
                 *befunde("Fehler", a.get("fehler")), *befunde("Hinweise", a.get("hinweise"))])
        return 1

    fehlend = a.get("fehlend", [])
    with concurrent.futures.ThreadPoolExecutor(PARALLEL) as pool:
        fehler = [f for f in pool.map(lambda p: hochladen(host, a["upload"], a["upload_token"], ordner, p), fehlend) if f]
    if fehler:
        bericht(["## Nicht veroeffentlicht", "Das Hochladen ist fehlgeschlagen:", *[f"- {f}" for f in fehler[:20]]])
        return 1

    status, e = anfrage("POST", f"{host}/_host/v1/upload/{a['upload']}/abschluss", token=a["upload_token"], zeit=300)
    dauer = f"{len(dateien)} Dateien, {len(fehlend)} hochgeladen, {time.time() - start:.0f} Sekunden"
    if status == 200 and e.get("veroeffentlicht"):
        zeilen = ["## Veroeffentlicht", f"Adresse: {e.get('adresse')}", "",
                  f"Zugang gewuenscht: `{e.get('zugang_gewuenscht')}`, wirksam: `{e.get('zugang_wirksam')}`"]
        if e.get("freigabe_offen"):
            zeilen.append("Die Freigabe durch die IT ist noch offen. Bis dahin ist die Seite nur intern erreichbar.")
        if e.get("meldung"):
            zeilen.append(e["meldung"])
        bericht(zeilen + befunde("Hinweise", e.get("hinweise")) + ["", dauer])
        ausgabe = os.environ.get("GITHUB_OUTPUT")
        if ausgabe:
            with open(ausgabe, "a", encoding="utf-8") as f:
                f.write(f"adresse={e.get('adresse')}\n")
        return 0
    bericht(["## Nicht veroeffentlicht", e.get("meldung", f"Der Host antwortet mit Status {status}."),
             *befunde("Fehler", e.get("fehler")), *befunde("Hinweise", e.get("hinweise")), "", dauer])
    return 1


if __name__ == "__main__":
    sys.exit(main())
