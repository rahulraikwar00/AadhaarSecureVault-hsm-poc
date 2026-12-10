# Aadhaar Secure Vault

[![CI/CD](https://github.com/rahulraikwar/aadhaar-hsm-poc/actions/workflows/ci.yml/badge.svg)](https://github.com/rahulraikwar/aadhaar-hsm-poc/actions)
[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Code Coverage](https://codecov.io/gh/rahulraikwar/aadhaar-hsm-poc/branch/master/graph/badge.svg)](https://codecov.io/gh/rahulraikwar/aadhaar-hsm-poc)

A self-installable, open-source proof-of-concept for secure on-premises Aadhaar storage using tokenization and HSM-backed encryption.

> ⚠️ Proof-of-concept only — mock HSM by default, in-memory vault, no authentication or TLS. Do not use with real Aadhaar numbers. See [SECURITY.md](SECURITY.md).

## Overview

This project implements a **two-service tokenization architecture**:

- **business-api** never stores a plaintext Aadhaar number. Its SQLite database holds only `user_id`, `reference_key`, `name`, and `created_at`.
- **vault-api** receives the full Aadhaar payload, encrypts it behind an HSM interface, and returns a `reference_key` (`ref-`UUID) plus a masked Aadhaar value.
- Retrieval reverses the flow: business-api looks up the reference key, vault-api decrypts, and the full payload is returned — proving the encrypt → store-token → decrypt round-trip.

### Key features

- Token-only storage in the business service (no plaintext Aadhaar column anywhere)
- HSM-backed encryption in the vault — mock HSM by default, SoftHSM2 via PKCS#11 when configured
- Field-level masking (Aadhaar, email, phone) for safe display/logging
- Soft delete by reference key; afterwards masked reads and detokenization return 404
- Interactive browser demo served by Docker Compose — no manual page server needed

## Architecture

![Architecture Diagram](docs/architecture.png)

Source: [docs/architecture.mmd](docs/architecture.mmd) (regenerate the PNG with
`npx @mermaid-js/mermaid-cli -i docs/architecture.mmd -o docs/architecture.png`).

```text
Browser ──:8081──▶ web (nginx)          serves index.html + demo.html
        ──:8000──▶ business-api ──────▶ vault-api :8001
        ──:8001──▶ vault-api            tokenize / detokenize (internal)
                                      masked / delete (direct from browser)
```

| Service        | Port (host) | Stores |
| -------------- | ----------- | ------ |
| `web` (nginx)  | 8081        | Nothing — serves `index.html`, `demo.html`, `logo.svg` (read-only mounts) |
| `business-api` | 8000        | SQLite rows: `user_id`, `reference_key`, `name`, `created_at` only |
| `vault-api`    | 8001        | Encrypted payloads in memory, keyed by `reference_key`; masked copies |

All three services share the `aadhaar-network` Docker network. business-api talks to vault-api internally over `http://vault-api:8001`; the browser demo calls both APIs directly on their host-published ports.

## Quick Start

### Prerequisites

- Docker with Docker Compose

### Run everything

```bash
git clone https://github.com/rahulraikwar00/aadhaar-hsm-poc.git
cd aadhaar-hsm-poc

./start.sh            # recommended: builds+starts all services, waits for
                      # health checks, then prints every URL to open
                      # add --open to also launch the demo in your browser

# …or manually, without the helper script:
docker compose up -d --build
docker compose ps
```

Then open:

- <http://localhost:8081> — project page (`index.html`)
- <http://localhost:8081/demo.html> — interactive demo (register → retrieve → list → mask/delete)

The demo page shows green/red health indicators for both APIs and the vault's HSM mode (mock/real). If the indicators are red, the APIs are not running — check `docker compose ps` and `docker compose logs`.

### Try the API

```bash
# 1. Register a user (business-api forwards the payload to the vault).
#    Response contains user_id, reference_key and masked_aadhaar ONLY.
curl -X POST http://localhost:8000/register \
  -H "Content-Type: application/json" \
  -d '{
    "aadhaar_number": "123456789012",
    "name": "Jane Example",
    "email": "jane@example.com",
    "phone": "9876543210"
  }'

# 2. Retrieve the user — vault-api decrypts the full payload (round-trip).
curl http://localhost:8000/user/<USER_ID>

# 3. List users — reference keys only, no Aadhaar column.
curl http://localhost:8000/users

# 4. Masked view, direct from vault-api.
curl http://localhost:8001/masked/<REFERENCE_KEY>

# 5. Soft delete — afterwards the reference returns 404 everywhere.
curl -X DELETE http://localhost:8001/delete/<REFERENCE_KEY>

# Health checks (vault also reports "hsm_mode": "mock" | "real")
curl http://localhost:8000/health
curl http://localhost:8001/health
```

Use the `user_id` and `reference_key` values from step 1 in steps 2–5.

## API Endpoints

### business-api (`:8000`)

| Method | Endpoint         | Description |
| ------ | ---------------- | ----------- |
| GET    | `/`              | Service info |
| GET    | `/health`        | Health check |
| POST   | `/register`      | Tokenize Aadhaar via vault-api; store only the reference key |
| GET    | `/user/{user_id}` | Look up reference key, detokenize, return full payload |
| GET    | `/users`         | List users (`user_id`, `reference_key`, `name`, `created_at`) |

### vault-api (`:8001`)

| Method | Endpoint                    | Description |
| ------ | --------------------------- | ----------- |
| GET    | `/`                         | Service info incl. `hsm_mode` |
| GET    | `/health`                   | Health check incl. `hsm_mode` |
| POST   | `/tokenize`                 | Encrypt payload, return `reference_key` + masked Aadhaar |
| GET    | `/detokenize/{reference_key}` | Decrypt and return full payload (internal mainly) |
| GET    | `/masked/{reference_key}`   | Masked payload only |
| DELETE | `/delete/{reference_key}`   | Soft delete; later reads return 404 |
| GET    | `/keys`                     | List HSM keys / mock key |

### web (`:8081`)

Static files only: `/` → `index.html`, `/demo.html`, `/logo.svg`. Only those three files are mounted into the container — the rest of the repo (source, config, databases) is not served.

## Data masking

- Aadhaar: `xxxxxxxx9012` (last 4 digits visible)
- Email: `jxxe@example.com` (first/last character of the local part kept)
- Phone: `xxxxxx3210` (last 4 digits visible)

## Environment variables

| Variable           | Default                           | Used by      | Description |
| ------------------ | --------------------------------- | ------------ | ----------- |
| `USE_MOCK_HSM`     | `true`                            | vault-api    | `true` = mock HSM; `false` = SoftHSM2 via PKCS#11 |
| `MOCK_HSM_KEY`     | `aadhaar-hsm-mock-key-2025`       | vault-api    | Mock HSM key material (demo only) |
| `HSM_LIBRARY`      | `/usr/lib/softhsm/libsofthsm2.so` | vault-api    | SoftHSM library path (real mode only) |
| `HSM_TOKEN_LABEL`  | `AuthToken`                       | vault-api    | SoftHSM token label (real mode only) |
| `HSM_USER_PIN`     | `12345678`                        | vault-api    | SoftHSM user PIN (real mode only) |
| `VAULT_API_URL`    | `http://vault-api:8001`           | business-api | Internal vault-api base URL |
| `BUSINESS_DB_PATH` | `./business.db`                   | business-api | SQLite database path |

Note: the vault store is **in-memory** in this POC. Restarting vault-api loses encrypted payloads, after which business-api retrieval for those users returns 404 ("Vault data not found or deleted") even though the business rows remain.

## Project structure

```text
aadhaar-hsm-poc/
├── index.html              # Project page (served by web at :8081)
├── demo.html               # Interactive demo (served by web at /demo.html)
├── logo.svg
├── docker-compose.yml      # web + business-api + vault-api
├── start.sh                # Start everything + print URLs (recommended)
├── stop.sh                 # Stop everything
├── business_api/
│   ├── main.py             # /register, /user/{id}, /users, /health (SQLite)
│   └── Dockerfile
├── vault_api/
│   ├── main.py             # /tokenize, /detokenize, /masked, /delete, /keys (HSM)
│   └── Dockerfile
├── shared/
│   └── models.py           # Pydantic models shared by both services
├── docs/
│   ├── architecture.mmd    # Diagram source
│   └── architecture.png    # Rendered diagram
├── tests/                  # Unit + integration tests (pytest)
├── requirements.txt
└── README.md
```

## Running tests

```bash
pip install -r requirements.txt
pytest -q
```

Or exercise the live stack with the curl flow above, or walk through
<http://localhost:8081/demo.html> in a browser.

## Stopping

```bash
./stop.sh                              # stop all services (recommended)
# or manually:
docker compose down                    # stop all services
docker compose logs -f                 # follow logs while running
```

## Roadmap

- [ ] Persistent vault storage (database-backed encrypted payloads)
- [ ] Hardened real-HSM integration (key ceremony, rotation)
- [ ] API authentication and authorization
- [ ] TLS/HTTPS termination
- [ ] Rate limiting

## License

MIT — see [LICENSE](LICENSE).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.

## Security

See [SECURITY.md](SECURITY.md) for security policy and known limitations. This software is a proof-of-concept and is not production-ready.
