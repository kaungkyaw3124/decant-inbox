#!/usr/bin/env bash
set -euo pipefail

test -f bot/main.py && test -f tests/test_flow.py || {
    echo "Use the channel-poster-bot checkout for this job." >&2
    exit 2
}
container=channel-poster-bot
image=$(docker inspect -f '{{.Image}}' "$container")
for test_file in tests/test_bot.py tests/test_flow.py tests/test_movie_flow.py; do
    test -f "$test_file"
    docker run --rm --network none -v "$PWD/bot:/workspace/bot:ro" \
        -v "$PWD/tests:/workspace/tests:ro" -w /workspace \
        --entrypoint python "$image" "$test_file"
done

if [[ ${1:-} != --tests-only ]]; then
    test "$(docker inspect -f '{{.State.Status}}' "$container")" = running
    find bot -type f -name '*.py' -print0 | while IFS= read -r -d '' file; do
        source_hash=$(sha256sum "$file")
        live_hash=$(docker exec "$container" sha256sum "/app/$file")
        test "${source_hash%% *}" = "${live_hash%% *}"
    done
fi
