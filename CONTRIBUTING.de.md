[English](CONTRIBUTING.md) | **Deutsch**

# Mitmachen

- Fehler und Ideen als Issue, Änderungen als Pull Request. Klein und mit einem Thema.
- Issues und Pull Requests auf Deutsch oder Englisch. Doku und Oberfläche gibt es in beiden Sprachen: neue Texte im Code auf
  Deutsch, die Übersetzung in `static/i18n/en.json`, Änderungen an der Doku in beiden Fassungen.
- Neue Gerätetypen nur mit einem Skript in `sensors/` und einem Eintrag in `sensors.json`, ohne Sonderfälle im Kern.
- **Sprache hinzufügen:** `static/i18n/en.json` als `<kürzel>.json` kopieren (z. B. `fr.json`), `_name` auf den Namen in dieser
  Sprache setzen und die Werte übersetzen. Schlüssel und Platzhalter wie `{0}` bleiben. Mehr ist nicht nötig, das Menü zeigt
  jede vorhandene Datei.
- Code-Stil wie im vorhandenen Code, JavaScript ohne Framework, knappe Kommentare.
- Keine Zugangsdaten, Hostnamen oder Adressen des eigenen Netzes einchecken.
- Mit dem Einreichen steht der Beitrag unter der GPL-3.0 (siehe LICENSE).
- Bei jedem Push und Pull Request laufen die automatischen Tests (GitHub Actions, Python 3.11 und 3.13). Bitte trotzdem kurz
  beschreiben, wie die Änderung geprüft wurde, besonders wenn sie auf einem echten Pi ausprobiert wurde.

## Tests

Die Tests laufen unter Linux oder macOS (unter Windows in WSL) mit Python 3.11 oder neuer, ein Raspberry Pi ist nicht nötig:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
```

- Keine Hardware und keine Dienste nötig: pinctrl und die sudo-Hilfsskripte sind nachgebildet, die MQTT-Verbindung ist
  ersetzt, libgpiod und serielle Ports werden nie geöffnet. Echte Systemdateien wie `config.txt` werden nie angefasst: Alle Pfade zeigen in temporäre Ordner, und ein Test scheitert, sobald er `/boot`,
  `/proc`, `/sys` oder eine Gerätedatei öffnet oder ein echtes Programm startet.
- `requirements-dev.txt` ergänzt nur pytest. Auf dem Pi wird allein `requirements.txt` installiert.
- `sensors.json` wird automatisch geprüft, ein neuer Gerätetyp ist also getestet, sobald Skript und Eintrag da sind. Neue Texte
  brauchen einen Eintrag in `static/i18n/en.json`, sonst scheitert `tests/test_i18n.py`.
- Ein mit `xfail` markierter Test beschreibt einen bekannten Fehler. Ist der Fehler behoben, besteht der Test unerwartet und
  der Lauf scheitert, dann die Markierung entfernen.
