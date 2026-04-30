# CoreBrain-Lite Quick Runbook

## First-time setup

```bash
cd /home/derek/.openclaw/workspace-main/corebrain-lite
cp .env.example .env
corebrain init
```

Fill `.env` with:

```bash
COREBRAIN_TELEGRAM_BOT_TOKEN=...
COREBRAIN_TELEGRAM_CHAT_ID=...
```

## Manual verification

```bash
corebrain doctor
corebrain dream run
corebrain dream status
corebrain dream notify --push
```

## Scheduled run

```bash
bash scripts/run_dream_cycle.sh
```

Cron example:

```cron
15 2 * * * /bin/bash /home/derek/.openclaw/workspace-main/corebrain-lite/scripts/run_dream_cycle.sh >> /home/derek/.openclaw/workspace-main/corebrain-lite/logs/dream-cycle.log 2>&1
```

## Useful commands

```bash
corebrain dream scan
corebrain dream dedupe
corebrain dream repair
corebrain dream remind
corebrain dream notify --push
corebrain dream status
```

## Troubleshooting

- If no push arrives, check `.env` and the chat id.
- If status is empty, run `corebrain dream run` once.
- If cron is silent, confirm the script is executable.
