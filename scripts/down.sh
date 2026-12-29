#!/usr/bin/env bash
# Stops what scripts/up.sh started.
# shellcheck source=scripts/env.sh
source "$(dirname "$0")/env.sh"
for file in "$ROOT"/run/*.pid; do
  [ -e "$file" ] || continue
  kill "$(cat "$file")" 2>/dev/null
  rm -f "$file"
done
