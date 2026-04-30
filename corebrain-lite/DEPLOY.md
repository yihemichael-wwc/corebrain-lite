# CoreBrain-Lite Deployment Checklist

For a copy-paste command list, see [`RUNBOOK.md`](RUNBOOK.md).

## 1. Initialize the workspace

```bash
corebrain init
```

This creates the workspace directory and initializes the database.

## 2. Configure Telegram push (optional but recommended)

Create a local `.env` file or export the variables in your shell:

```bash
COREBRAIN_TELEGRAM_BOT_TOKEN=...
COREBRAIN_TELEGRAM_CHAT_ID=...
```

You can also start from the included sample:

```bash
cp .env.example .env
```

## 3. Run a manual notification test

```bash
corebrain dream notify --push
```

If the environment variables are set correctly, a Telegram notification should be sent.

## 4. Inspect the latest Dream Cycle state

```bash
corebrain dream status
```

This shows the most recent jobs and whether a push occurred.

## 5. Schedule the cycle

Use the provided shell wrapper:

```bash
bash scripts/run_dream_cycle.sh
```

Then add it to cron:

```cron
# Every day at 02:15
15 2 * * * /bin/bash /absolute/path/to/corebrain-lite/scripts/run_dream_cycle.sh >> /absolute/path/to/corebrain-lite/logs/dream-cycle.log 2>&1
```

If you use cron, make sure the environment variables are available to the job.

## 6. Quick health checks

```bash
corebrain doctor
corebrain dream status
```

## 7. Troubleshooting

- **No push occurs**: verify `COREBRAIN_TELEGRAM_BOT_TOKEN` and `COREBRAIN_TELEGRAM_CHAT_ID`
- **No jobs appear**: run `corebrain init` and check the database path in config
- **Cron does nothing**: confirm the script path is absolute and executable
- **Status is empty**: run `corebrain dream run` once to seed the job history
