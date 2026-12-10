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
[ -d "$DEST" ] && mv "$DEST" "$DEST.old.$$"
mv "$DEST.new" "$DEST"
VERSION=$(sed -n 's/^version: *//p' "$DEST/plugin.yaml" | head -1 | tr -d '"')
echo "install.sh: installed $VERSION to $DEST"

if [ -n "${HERMES_FILES_RESTART_CMD:-}" ]; then
  sh -c "$HERMES_FILES_RESTART_CMD" || echo "install.sh: restart command failed (non-fatal)" >&2
fi
