#!/usr/bin/env bash
set -euo pipefail
printf 'GITHUB_CODEX_READY_V2\n' | cmp - ready.txt
