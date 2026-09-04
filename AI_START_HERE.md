# AI start here

Use this as the cold-start navigation for `sangtrx/curren`.

## Authority order

1. `AGENTS.md`
2. `docs/PROJECT_STATUS.md`
3. `README.md`
4. `docs/API_CONTRACT.md`
5. `docs/ARCHITECTURE.md`
6. affected source/tests

Resolve current checkout identity with Git before changing code. Do not infer current behavior from old
chat history, archived Curren repositories, or public marketing copy.

## What this repo is

This is the public Curren developer/platform repository:

```text
private sanitized publication input
 -> strict public publication contract
 -> read model / proof projections
 -> read-only HTTP API
 -> Python client / CLI / MCP / integrations
```

The canonical public landing page is `sangtrx/curren-landing-page` and is a separate repository.

## Public repository boundaries

`curren` maintains the public API, client SDK, CLI, MCP adapter, and distribution contracts.
The public website is maintained separately at [curren.tech](https://curren.tech/).
Upstream signal creation, private account management, and trading execution are outside this repository.
Integrations must use versioned, sanitized contracts rather than shared databases or copied private source.

## Safe local/host checks

```bash
python -m pip install -e '.[dev,mcp]'
python -m compileall -q src
pytest -q
ruff check .
python -m build
```

Use Docker/plugin checks when the changed scope requires them. Production deployment/publication remains
a separate explicitly authorized action.
