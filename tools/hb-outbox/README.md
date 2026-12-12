# HB Outbox

Save a story on the Desktop and it posts. For Matthew's PC (Windows), Dec 12 2026.

- `Install HB Outbox.cmd`: double-click once. Paste a GitHub fine-grained token for this repo
  (Contents: Read and write, Pull requests: Read and write). It makes the **HB Outbox** folder on the Desktop,
  starts the watcher (blue "i" in the tray) and starts it again at every sign-in (a shortcut in the Startup folder).
  The token is stored encrypted for that Windows user only (DPAPI) in `%LOCALAPPDATA%\HBOutbox`.
- `Uninstall HB Outbox.cmd`: stops it and removes it and the token. The Desktop folder stays.
- `HB-Outbox.ps1`: the watcher. A `.docx`, `.txt`, `.md` or `.html` file saved in the folder, unchanged for
  8 seconds and not open in Word, is uploaded to `inbox/stories/` (branch, pull request, squash merge, same as the
  desk). It then moves to `HB Outbox\Posted`. Same file name again = the same dispatch, updated.
- Server side: `.github/workflows/inbox.yml` runs `python -m mac.inbox`, which files each upload as a dispatch
  (same rules as the desk's Bring in a story) and starts collect.yml's dispatch lane. Live in about 10 minutes.
- Log: `%LOCALAPPDATA%\HBOutbox\outbox.log` (tray icon, right-click, Open log).
