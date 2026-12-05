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
- Every push and pull request runs the automated tests (GitHub Actions, Python 3.11 and 3.13). Please also describe briefly
  how you checked the change, especially if you tried it on a real Pi.

## Tests

The tests run on Linux or macOS (on Windows in WSL) with Python 3.11 or newer, no Raspberry Pi needed:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
```

- No hardware or services needed: pinctrl and the sudo helpers are simulated, the MQTT connection is replaced, libgpiod and
  serial ports are never opened. Real system files such as `config.txt` are never touched: all paths point to temporary folders, and a test fails as soon as it opens `/boot`,
  `/proc`, `/sys` or a device file or starts a real program.
- `requirements-dev.txt` only adds pytest. The Pi installs `requirements.txt` alone.
- `sensors.json` is checked automatically, so a new device type is tested as soon as it has its script and entry. New texts
  need an entry in `static/i18n/en.json`, otherwise `tests/test_i18n.py` fails.
- A test marked `xfail` documents a known bug. Once the bug is fixed the test passes unexpectedly and fails the run, then
  remove the marker.
