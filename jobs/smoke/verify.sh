#!/usr/bin/env bash
set -euo pipefail
printf 'GITHUB_CODEX_READY\n' | cmp - ready.txt
