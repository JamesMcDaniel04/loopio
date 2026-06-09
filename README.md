# LoopForge

LoopForge turns reviewed model corrections into a versioned training dataset, trains a candidate through a provider adapter, and runs a similarity-based evaluation gate.

## Run locally

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:3000`. The mock provider works without credentials.

For a complete demo workspace, click **Load demo workspace** on an empty dashboard or run:

```bash
docker compose exec api python scripts/seed_demo.py
```

This creates 40 approved corrections, a versioned 32/8 training-eval split, a completed mock
candidate, and a similarity-based candidate report.

## Validation status

- The deterministic mock provider passes the complete import, review, compile, train, and eval workflow.
- The real Together round-trip gate remains pending until `TOGETHER_API_KEY` is supplied and the paid spike is run.
- ICP correction validation remains an external prerequisite: confirm three target founders have corrected outputs, not only thumbs-down signals.

## Provider spike

The Together round-trip spike is intentionally separate from the application:

```bash
cd apps/api
python -m venv .venv
source .venv/bin/activate
pip install -e .
TOGETHER_API_KEY=... python scripts/together_roundtrip.py sample-data/training.jsonl
```

This uploads the file, creates a fine-tune, polls until completion, and runs candidate inference. Fine-tuning incurs provider cost.

## Verify

```bash
cd apps/api && pytest
pnpm install && pnpm typecheck && pnpm lint && pnpm build && pnpm test:e2e
```

Database changes are managed through Alembic. API startup automatically upgrades an empty database
and safely stamps databases created by the pre-migration MVP.
