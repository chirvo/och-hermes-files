#!/bin/sh
# Install hermes-files into a box's Hermes home, checksum-verified, fail-soft.
#
#   ./install.sh /path/to/hermes-files-0.1.0.tar.gz <sha256>
#
# Contabo does not deliver cloud-init user-data (see OPS-DASHBOARD.md in the
# oneclickhermes repo), so the provisioning Workflow runs this over SSH after the
# machine is up. Exit codes: 0 installed, 2 checksum mismatch, 3 unpack failed.
# A non-zero exit must never stop the machine from starting: the caller logs it.
set -eu

TARBALL="${1:?usage: install.sh <tarball> <sha256>}"
EXPECTED="${2:?usage: install.sh <tarball> <sha256>}"
HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
DEST="$HERMES_HOME/plugins/hermes-files"

ACTUAL=$(sha256sum "$TARBALL" | cut -d' ' -f1)
if [ "$ACTUAL" != "$EXPECTED" ]; then
  echo "install.sh: checksum mismatch (want $EXPECTED, got $ACTUAL)" >&2
  exit 2
fi

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
tar -xzf "$TARBALL" -C "$STAGE" || { echo "install.sh: unpack failed" >&2; exit 3; }

mkdir -p "$HERMES_HOME/plugins"
rm -rf "$DEST.new"
mv "$STAGE/hermes-files" "$DEST.new"
if [ -d "$DEST" ]; then
  # Keep one rollback copy, drop any older one: repeated installs used to fill
  # the plugins directory with an .old.<pid> per run.
  for old in "$DEST".old.*; do
    [ -e "$old" ] && [ "$old" != "$DEST.old.$$" ] && rm -rf "$old"
  done
  mv "$DEST" "$DEST.old.$$"
  mv "$DEST.new" "$DEST"
else
  mv "$DEST.new" "$DEST"
fi
VERSION=$(sed -n 's/^version: *"\{0,1\}\([0-9][0-9.]*\)"\{0,1\}.*/\1/p' "$DEST/plugin.yaml" | head -1)
echo "install.sh: installed $VERSION to $DEST"

# Enable it, or the dashboard discovers the plugin and refuses to mount it:
# "mount skip: not in plugins.enabled". Found by installing on a real box —
# a plugin that is present but not enabled looks identical to one that works,
# until you click the tab. Fail-soft: no `hermes` on PATH yet (a box still being
# provisioned) just means provisioning enables it later.
if command -v hermes >/dev/null 2>&1; then
  HERMES_HOME="$HERMES_HOME" hermes plugins enable hermes-files >/dev/null 2>&1 \
    || echo "install.sh: could not enable the plugin (non-fatal)" >&2
else
  echo "install.sh: hermes not on PATH; enable the plugin during provisioning" >&2
fi

if [ -n "${HERMES_FILES_RESTART_CMD:-}" ]; then
  sh -c "$HERMES_FILES_RESTART_CMD" || echo "install.sh: restart command failed (non-fatal)" >&2
fi
