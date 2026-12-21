#!/bin/sh
# =============================================================================
# One-step install:
#   ./install.sh            current repository only (local core.hooksPath)
#   ./install.sh --global   all repositories (global core.hooksPath)
# Equivalent to: bin/commitlint install [--global]
# =============================================================================
set -u

_root=$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || exit 1
exec "$_root/bin/commitlint" install "$@"
