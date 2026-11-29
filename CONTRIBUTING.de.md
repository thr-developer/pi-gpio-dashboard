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
- Automatische Tests gibt es noch nicht. Bitte kurz beschreiben, wie die Änderung geprüft wurde.
