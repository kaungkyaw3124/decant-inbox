# Schedule movie posts in a dedicated Telegram channel

Add an owner-only `/movie` workflow to the channel poster bot:

1. Ask for the intro first. Accept photos, videos and a caption, or a text-only intro. Keep collecting across pauses. Use `/done` to move on once the intro is nonempty.
2. Ask for the movie. Accept one Telegram video or one movie file sent as a document. Preserve its Telegram file ID and type for reuse. Confirm receipt and wait for `/done`. Reject an empty step, and make it clear how to cancel and start over if the wrong movie was selected.
3. Reuse the existing Myanmar time options, preview and confirmation, including `now`. Show what will be posted and where. At publish time, send the intro first and the movie second to the dedicated movie channel. Use the existing queued-post controls where compatible, including cancellation and rescheduling. Keep existing free and premium drafts, schedules and destinations working.

Add private owner-only `/moviechannel <channel_id>` setup. The owner adds the bot to the channel as an admin with permission to post, then sets the channel's numeric ID. Validate that Telegram reports a channel and the bot can post before saving it in persistent bot storage. With no channel configured, `/movie` should explain setup. Store the destination in the queued movie post when it is scheduled so changing the setting only affects future posts. Require an explicit destination on movie posts so a missing setting can never silently send to an existing free or premium channel.

Reuse the existing scheduler and database migration patterns. Track successful intro delivery before sending the movie so a confirmed movie send failure can be retried without reposting the intro. Treat an uncertain Telegram send result with the existing failure and retry safeguards, and give the owner enough information to check the channel. Do not post real media or change channel settings for testing.

Add a fake Telegram test script at `tests/test_movie_flow.py` using the existing project test style, including missing or invalid configuration, unauthorized caller, the two collection steps and empty `/done`, cancellation, restart of the scheduler with a saved draft in the queue, and due-time publishing of the intro then movie to the chosen channel only. Include the document path and a retry after a confirmed movie send failure. Keep the existing test suite passing. Run this job's pinned `verify.sh --tests-only` before deploying.

After tests pass, deploy only the poster-bot service via `docker compose up -d --build --no-deps poster-bot`. Preserve the current environment and database. Report the channel setup command and any remaining blocker. The full verifier checks both tests and deployed files. Leave project changes in the VPS checkout.
