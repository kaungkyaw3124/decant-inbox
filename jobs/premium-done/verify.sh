#!/usr/bin/env bash
set -euo pipefail

container=channel-poster-bot
image=$(docker inspect -f '{{.Image}}' "$container")
test_args=(--rm --network none -v "$PWD:/workspace:ro" -w /workspace --entrypoint python "$image")
docker run "${test_args[@]}" tests/test_bot.py
docker run -i "${test_args[@]}" - <<'PY'
import asyncio
import json
import runpy

t = runpy.run_path("tests/test_flow.py")
main, calls = t["main"], t["calls"]


async def check():
    request = t["FakeReq"]
    builder = main.Application.builder().token("123:ABC").request(request()).get_updates_request(request())
    app = main.build_app(builder)
    await app.initialize()
    await app.start()

    async def feed(update):
        await app.process_update(t["Update"].de_json(update, app.bot))

    try:
        await feed(t["text"]("/new"))
        await feed(t["photo"](100, g="free"))
        await feed(t["text"]("/done"))
        assert app.user_data[42]["phase"] == "premium"
        await feed(t["text"]("/done"))
        assert app.user_data[42]["phase"] == "premium", "empty /done closed premium"
        for i in range(10):
            await feed(t["video"](i, g="one"))
        await asyncio.sleep(1.6)
        assert app.user_data[42]["phase"] == "premium", "a pause closed premium"
        await feed(t["text"]("tomorrow 19:00"))
        assert app.user_data[42]["phase"] == "premium", "time closed premium before /done"
        for i in range(10, 30):
            await feed(t["photo"](i, g="two" if i < 20 else "three"))
        await feed(t["video"](30))
        await asyncio.sleep(1.6)
        draft = app.user_data[42]["draft"]
        assert app.user_data[42]["phase"] == "premium", "the limit closed premium"
        assert [item["file_id"] for item in draft["premium_media"]] == [
            *(f"V{i}" for i in range(10)), *(f"P{i}" for i in range(10, 30))
        ]
        await feed(t["text"]("/done"))
        assert app.user_data[42]["phase"] == "time"
        await feed(t["video"](31))
        assert app.user_data[42]["phase"] == "time" and len(draft["premium_media"]) == 30
        calls.clear()
        await feed(t["text"]("tomorrow 19:00"))
        albums = [p["media"] for event, p in calls if event == "sendMediaGroup"]
        albums = [json.loads(a) if isinstance(a, str) else a for a in albums]
        assert [len(a) for a in albums[:3]] == [10, 10, 10]
        badge = f"🔒 PREMIUM · Code {draft['code']}"
        assert all(a[0]["caption"] == badge for a in albums[:3])
    finally:
        await app.stop()
        await app.shutdown()


asyncio.run(check())
PY

if [[ ${1:-} != --tests-only ]]; then
    test "$(docker inspect -f '{{.State.Status}}' "$container")" = running
    for name in main.py poster.py db.py; do
        local_hash=$(sha256sum "bot/$name")
        live_hash=$(docker exec "$container" sha256sum "/app/bot/$name")
        test "${local_hash%% *}" = "${live_hash%% *}"
    done
fi
