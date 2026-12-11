# GitHub plans for VPS Codex

Publish each plan to the `codex-plans` branch as
`jobs/JOB_NAME/PLAN.md` and `jobs/JOB_NAME/verify.sh`.
Use a lowercase job name with letters, digits, hyphens or underscores.
The plan describes the desired behavior and completion criteria. The verifier
runs from the project checkout and exits successfully only if the checks pass.

On the VPS, launch a job and watch its progress:

```bash
~/bin/run-codex-plan JOB_NAME
journalctl --user -u codex-job-JOB_NAME -f
```

Each launch fetches the latest branch and pins both files to one Git commit.
Updating either file starts a fresh Codex session. Relaunching the same revision
resumes its session. A running job keeps the revision it started with.
The runner continues until Codex reports completion and the verifier passes.
It exits on a blocker, an execution error, or after 12 turns. Logs are under
`~/codex-jobs/JOB_NAME/revisions/`.

The default checkout is `~/telegram-product-requests`. The VPS operator can
set a different local checkout with `~/codex-jobs/JOB_NAME/repo.txt`.
The installed smoke job uses a disposable checkout.

This branch is public. Keep secrets, customer data and private operational
details out of it. The VPS runs the verifier as the SSH user, so publish only
verifiers you trust.
