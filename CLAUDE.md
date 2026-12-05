# Rules for AI agents

These rules apply to every AI agent (Claude and others) that changes this repository. Background: [README.md](README.md),
[CONTRIBUTING.md](CONTRIBUTING.md), [docs/design-decisions.md](docs/design-decisions.md).

## Working rules

1. **Changes only via pull requests.** Work on your own branch in small commits with one topic each, open a pull request
   and never merge it yourself. Never push to `main` directly.
2. **Tests without hardware.** Tests must run without a Raspberry Pi: mock `pinctrl` and every other `subprocess` call,
   libgpiod, serial ports and MQTT. Use the fixtures in `tests/conftest.py`. Run `python -m pytest` before every pull
   request and keep it green.
3. **Never touch system files.** Never read or write real `config.txt`, `cmdline.txt`, `/proc`, `/sys`, `/dev`, `/etc` or
   `/var/lib` files, neither in tests nor while trying something out. Use `tmp_path` and the `GPIO_APP_*` environment
   variables. Do not run `install.sh`, `uninstall.sh`, the helpers in `deploy/` or `sudo`.
4. **Documentation in both languages, always in sync.** Every documentation change goes into the English and the German
   file (`README.md` / `README.de.md`, `CONTRIBUTING*.md`, `CHANGELOG*.md`, `SECURITY*.md`, `docs/*.md` / `docs/*.de.md`)
   in the same pull request, with the same content.

## Project conventions

- **Behaviour changes only on purpose.** Housekeeping (tests, CI, docs) must not change what the app does. If a test finds a
  bug, do not fix it silently: mark the test `xfail(strict=True)` with the reason and list the bug in the pull request.
- **Device types** only via a script in `sensors/` and an entry in `sensors.json`, no special cases in the core
  (design decision no. 1).
- **Texts:** the base language in the code is German. Every new text shown to people needs its English translation in
  `static/i18n/en.json`, with the same placeholders (`{0}`, `{1}`). `tests/test_i18n.py` checks this.
- **Changelog:** every visible change gets an entry under "Unreleased" in `CHANGELOG.md` and under "Unveröffentlicht" in
  `CHANGELOG.de.md`.
- **Version:** `VERSION` is a date (`YYYY.MM.DD`) and must match `SCRIPT_VERSION` in `install.sh`; change both together.
- **Runtime dependencies** for the Pi stay in `requirements.txt`; tools for development and CI go into
  `requirements-dev.txt`. Supported: Raspberry Pi OS 12 (Bookworm, Python 3.11) and newer (Trixie, Python 3.13).
- **Security model:** switching only via POST, origin and CSRF checks, no CORS for changes, reading stays open (design
  decisions no. 6, 44, 47). Keep these properties.
- No credentials, host names or addresses of your own network in the repository.
- Code style as in the existing code, JavaScript without a framework, short comments.
