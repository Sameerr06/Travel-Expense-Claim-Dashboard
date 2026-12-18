# Accessibility, responsive and security checks (Day 17)

These checks guard the Day 17 fixes. They reuse the setup in `../regression`: the conftest, the fictional fixtures, the SQLite test database, the app wiring and the local servers.

| File | Checks |
|---|---|
| `test_security_regression.py` | CORS allowlist, error envelope for 404/405/500, malformed JSON, hidden review action called directly, URL id tampering, search text in the PostgREST `or` filter |
| `test_accessibility_responsive.py` | Skip link, keyboard form errors, success and decision announcements, focus after a refused review, comment `aria-invalid`; no horizontal overflow at 360/768/1280 px, phone filter toggle, decision before history on phones |

## Commands

From this folder, after the setup in `../README.md`:

```powershell
python -m ruff check .
python -m pytest test_security_regression.py -v
python -m pytest test_accessibility_responsive.py -v
```

No secrets are needed. The browser suite uses Microsoft Edge on Windows. Set `$env:PLAYWRIGHT_CHANNEL = ""` to use the bundled Chromium instead.
