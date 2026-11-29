**English** | [Deutsch](CONTRIBUTING.de.md)

# Contributing

- Bugs and ideas as issues, changes as pull requests. Small and about one topic.
- Issues and pull requests in English or German. Interface and documentation exist in both languages: new texts in the code in
  German, the translation in `static/i18n/en.json`, documentation changes in both versions.
- New device types only with a script in `sensors/` and an entry in `sensors.json`, no special cases in the core.
- **Adding a language:** copy `static/i18n/en.json` to `<code>.json` (e.g. `fr.json`), set `_name` to the name of the language in that
  language and translate the values. Keys and placeholders like `{0}` stay. Nothing else is needed, the menu lists every file.
- Code style as in the existing code, JavaScript without a framework, short comments.
- Do not commit credentials, host names or addresses of your own network.
- By submitting, your contribution is under the GPL-3.0 (see LICENSE).
- There are no automated tests yet. Please describe briefly how you checked the change.
