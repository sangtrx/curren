# Curren contributor guidance

## Repository scope

This repository owns the public read-only API contract, Python client, CLI, MCP server, sanitized publication ingestion and read model, track-record projections, and public integrations. The public website is https://curren.tech/.

Keep private research, signal generation, membership, payment, and execution systems outside this repository. Consume only explicitly sanitized public publication contracts.

## Start here

Read the current source and tests, then `AI_START_HERE.md`, `docs/PROJECT_STATUS.md`, `README.md`, `docs/API_CONTRACT.md`, `docs/ARCHITECTURE.md`, and task-specific documentation. See `WORKFLOW_AUTHORITY.md` for contribution workflow.

## Contribution workflow

Use current repository source and applicable tests as the technical authority. Coordinate scoped changes with maintainers, use isolated branches, reconcile upstream changes, review the entire diff, and verify the exact candidate revision before merge. Preserve concurrent work and enforced permissions. Keep internal task coordination, execution details, and operational records in authorized private channels.

## Safety and public/private contract

- Never read or commit `.env` secrets. `.env.example` is documentation only.
- Keep public ingestion strict and one-way: private systems publish sanitized contract objects; public clients never gain a path back into private source state.
- Do not add public trade-execution endpoints or MCP tools unless maintainers explicitly approve the product scope and separately review the security architecture.
- Do not claim `api.curren.tech` or a live signal feed is operational without current verified runtime evidence.
- Do not expose private strategy names, raw source IDs or messages, account IDs, credentials, private database structure, internal infrastructure, or operational details in public files, history, API errors, health endpoints, proofs, logs, or examples.
- Preserve server-enforced entitlement and visibility rules; clients and plugins must not be trusted to enforce private timing or authorization boundaries.
- Production deployments, credential changes, live publication, and external mutations require maintainer authorization.

## Validation

Inspect `docs/PROJECT_STATUS.md`, `pyproject.toml`, and affected tests before selecting the validation gate.

The full release validation is:

```bash
python -m pip install -e '.[dev,mcp]'
python -m compileall -q src
pytest -q
ruff check .
python -m build
docker build -t curren-api:local .
```

For plugin changes, also run repository-documented plugin validation. Report only checks that actually ran successfully.

## Completion

Verify the public/private boundary, review the full diff, pass applicable focused and full checks on the exact accepted revision, record acceptance evidence with maintainers, and confirm the accepted commit is present in the target branch. Clean up temporary branches and worktrees safely. A source merge is not evidence of a production deployment.
