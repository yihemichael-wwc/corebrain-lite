# CLI Notes

## Top-level commands

- `corebrain init`
- `corebrain doctor`
- `corebrain status`
- `corebrain search` (`--json` supported)
- `corebrain link`
- `corebrain event`
- `corebrain --env <name>` (loads `config/<name>.yaml` before running the command)

## Entity / source / task / page

- `corebrain source add`
- `corebrain entity upsert|get|list`
- `corebrain task create|list|complete`
- `corebrain page render|get` (`page get` supports `--json`)

## Dream Cycle

- `corebrain dream scan`
- `corebrain dream dedupe`
- `corebrain dream repair`
- `corebrain dream remind`
- `corebrain dream notify` (`--push` sends grouped Telegram notifications when env vars are set)
- `corebrain dream status`
- `corebrain dream run`
- `corebrain dream proposals`
- `corebrain merge proposals`
- `corebrain merge diff --task <task_id> [--group-index N]`
- `corebrain merge approve --task <task_id> [--group-index N] [--note ...]`
- `corebrain merge reject --task <task_id> [--group-index N] [--note ...]`

Dream notify uses bounded retry/backoff for transient Telegram push failures.

## Import / enrichment / jobs / backup / web

- `corebrain import markdown` (`--json` for machine-readable dry-run/apply summaries)
- `corebrain import json` (`--json` for machine-readable dry-run/apply summaries)
- `corebrain enrich import` (`--apply` to write changes; defaults to JSON output)
- `corebrain jobs list|status` (`jobs list` supports `--json`; `jobs status` summarizes Dream Cycle jobs and retry state)
- `corebrain backup create` (`--json` for manifest output)
- `corebrain web serve`

## Smoke test

Run the end-to-end CLI smoke test with:

```bash
python scripts/cli_smoke_test.py
```

It validates the documented command surface in a temporary workspace, including init/status/doctor, the minimal source→entity→task→page loop, search JSON output, import dry-runs, dream/jobs status, backup creation, and `web serve --help`.

## Notes

- `docs/phase3.md` is a planning document, not a CLI command.
