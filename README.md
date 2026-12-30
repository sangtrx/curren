# Curren

**A read-only market-signal API and developer toolkit for people and AI agents.**

Curren's public distribution layer exposes sanitized signal state, lifecycle events, outcomes, and verification data through a Python API, command-line client, MCP server, and Omarchy integration. It is the developer-facing component of [curren.tech](https://curren.tech/).

The strategy engine, private research data, trading execution, and account infrastructure are **not included** in this repository. Public clients cannot place trades or modify private trading state.

## What's implemented

| Component | Purpose |
| --- | --- |
| **REST API** | FastAPI read model for public and entitlement-controlled views |
| **Python CLI** | Inspect signals, lifecycle, results, and verification records |
| **MCP server** | Read-only tools for compatible AI agents |
| **Publication contract** | Strict, authenticated ingestion of sanitized records |
| **Omarchy integration** | Desktop status widget for delayed signal context |

**Status:** `v0.4.0` alpha. The source and public contracts are implemented; this is not a claim of 24/7 service availability, a paid API launch, or verified profitable trading performance. See [project status](docs/PROJECT_STATUS.md) for implementation and release boundaries.

## Quick start

Requirements: Python 3.11 or later.

```bash
git clone https://github.com/sangtrx/curren.git
cd curren
python -m pip install -e '.[dev,mcp]'
curren-api
```

The local server binds to `127.0.0.1:8000` by default and starts with an empty read model. In a second terminal:

```bash
curl http://127.0.0.1:8000/healthz
curl http://127.0.0.1:8000/v1/public/summary

curren --help
```

For MCP integrations, configure your MCP client to launch `curren-mcp` (stdio transport by default). The MCP server is not a general-purpose interactive CLI.

Alternatively, build the loopback-bound API container with:

```bash
docker compose up --build
```

Credentials and real publications are not needed for local API contract inspection. Use `.env.example` to identify supported environment variables; never commit an actual `.env`.

## Data and trust boundaries

```text
Private publisher
    │ authenticated, sanitized PublicationBatch
    ▼
Public read model (SQLite / append-only lifecycle)
    │
    ├── REST API
    ├── Python CLI
    ├── MCP tools
    └── Omarchy widget
```

The public model maintains immutable initial plans, append-only lifecycle evidence, terminal result projections, and replay watermarks. Schema validation rejects unknown private fields; read entitlements and trusted-proxy boundaries are enforced server-side.

This repository does not expose strategy source code, raw upstream messages, account credentials, trade execution endpoints, or privileged control surfaces.

## Documentation

| Document | Contents |
| --- | --- |
| [API contract](docs/API_CONTRACT.md) | Endpoints, read views, publication schema, response contracts |
| [Architecture](docs/ARCHITECTURE.md) | Storage, event integrity, replay and security boundaries |
| [Deployment](docs/DEPLOYMENT.md) | Self-hosting, TLS and configuration requirements |
| [Project status](docs/PROJECT_STATUS.md) | Implemented features and known limitations |
| [Security](SECURITY.md) | Vulnerability reporting and security considerations |
| [Contributing](CONTRIBUTING.md) | Development and contribution guidelines |

## Verify a change

```bash
python -m compileall -q src
pytest -q
ruff check .
python -m build
```

For container-related changes, also run `docker build -t curren-api:local .`. For Omarchy-specific changes, follow the plugin validation documented in the repository.

## License

[MIT](LICENSE). This license covers the code in this public repository, not any separate proprietary upstream research, account, or execution system.
