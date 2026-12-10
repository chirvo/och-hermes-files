# hermes-files

A Hermes **dashboard** plugin: browse, preview, upload and rename files on the
machine the agent runs on, and edit that machine's `.env` — from the machine's
own dashboard, not from a vendor's server.

This exists because "we never hold your key" is only true if the file tools run
next to the file. It is the counterpart to a control-plane dashboard that will
not touch customer machines.

## What it will not do

- No shell, ever (see the plan: a browser terminal is RCE with a login form).
- No delete in v1.
- No path outside the configured roots — not through `..`, not through a symlink.
- No value from `.env` leaves the box unless explicitly revealed, and every
  reveal and write is appended to an audit log.

## Roots

`HERMES_FILES_ROOTS` — `os.pathsep`-separated absolute paths. Default: `~/files`.
`/` and `$HOME` itself are refused as roots: a whitelist that contains everything
is not a whitelist.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Stdlib `unittest`, no pytest, no pip. This code ships to customer boxes where
installers are a liability, so it has to be testable there too.

## Status

`guard.py` — path confinement (done, 10 tests).
`plugin_api.py` — list/read/upload/rename/mkdir + audit (in progress).
`static/` — the dashboard tab (in progress).
