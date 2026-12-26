# TutuSec QA

**Build better. Test deeper. Ship safer.**

TutuSec QA tests web and mobile applications for security weaknesses, functional defects and quality issues before release. It runs established open-source scanners in isolated containers, merges their results into one tracked list, explains them in plain language and produces a PDF report.

![Screen recording of an assessment, from upload to PDF report](docs/tutusec-demo.gif)

> **Test only applications that you own or have written permission to test.** See [Responsible use](#responsible-use).

## Contents

[Features](#main-features) · [Formats](#supported-formats) · [Architecture](#architecture-overview) · [Requirements](#prerequisites) · [Install](#installation) · [Windows](#windows) · [Configure](#environment-configuration) · [Scanners](#scanner-configuration) · [AI](#ai-provider-configuration) · [Testing](#testing) · [Deploy](#deployment) · [Limits](#known-limitations) · [Contribute](#contributing)

## Main features

- Security, dependency, configuration, API, functional and accessibility tests from one upload
- Live progress for each tool. A tool that is missing or fails is reported, never hidden.
- Findings with evidence, impact, a recommended fix and a status you control
- Retest that marks a finding fixed only when the same check runs again and no longer detects it
- PDF reports that also list what was not tested
- Optional AI analyst (Anthropic or OpenAI), limited to the scanners' evidence
- Proof of control before any live address is tested

## Supported formats

| Upload | What runs |
| --- | --- |
| Project folder or `.zip` | Semgrep, OSV-Scanner, configuration review. Also ZAP, Playwright and axe-core when a built site (such as `dist`) is included, and an API specification review when an OpenAPI file is included |
| `.apk`, `.ipa` | MobSF static analysis |
| Verified live address | ZAP, Playwright, axe-core. Also Schemathesis when the upload includes an OpenAPI file |

Uploaded code is never installed or built, and uploaded pages run only inside an isolated container.

## Architecture overview

```
Browser ── web (nginx, static React) ── api (FastAPI) ── PostgreSQL ── worker ── Semgrep, OSV-Scanner, file reviews
                                                                          ├── runner (Playwright, axe-core, Schemathesis)
                                                                          ├── ZAP, MobSF
                                                                          └── scope proxy ── one verified host and port only
```

| Folder | Contents |
| --- | --- |
| `frontend/` | Website and workspace |
| `backend/` | API, worker, scanner modules (`tutusec/engines`), database migrations, tests |
| `runner/` | Container that opens untrusted pages, without internet access |
| `scopeproxy/` | The only way out of the sandbox network |
| `samples/` | A project with deliberate mistakes, and a fixed version |
| `scripts/` | Setup, rule download, demo recording |

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Technology stack

| Area | Used |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Radix UI, Recharts |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic, PostgreSQL 17, ReportLab |
| Scanners | Semgrep, OSV-Scanner, OWASP ZAP, Playwright, axe-core, Schemathesis, MobSF |
| Deployment | Docker Compose. The frontend can also be hosted as static files. |

## Prerequisites

TutuSec QA is not only a website. Scanning needs the backend, the database and the scanner containers running on your computer or server.

- Docker Desktop (Windows, macOS) or Docker Engine with Compose 2.24 or later (Linux)
- 8 GB of memory available to Docker, or 12 GB with mobile testing
- About 15 GB of free disk space, plus 3 GB for mobile testing
- Internet access for the first build. Expect a multi-gigabyte download, so use an unmetered connection.

All software used here is free. The optional AI analyst uses a paid API account that you supply.

## Installation

### Linux and macOS

```bash
git clone https://github.com/sortlight/tutusec-qa.git
cd tutusec-qa
sh scripts/setup.sh
docker compose up -d --build
```

`setup.sh` creates `.env` with random secrets and prints your access token. If you downloaded a ZIP, extract it and start from the third command.

### Windows

1. Install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with the WSL 2 option and start it.
2. Open PowerShell in the project folder.
3. Create `.env`. The script prints your access token.

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
   ```

4. Build and start.

   ```powershell
   docker compose up -d --build
   ```

If Docker reports too little memory, raise the limit in `%UserProfile%\.wslconfig`, then run `wsl --shutdown` and start Docker Desktop again.

### First assessment

1. Open <http://localhost:8080>, choose **Start testing** and enter the access token.
2. Choose **New assessment**, then **Choose folder**, and select `samples/demo-shop`.
3. When the assessment ends, upload `samples/demo-shop-fixed` to the same application and run it again to see fixes verified.

ZAP takes about a minute to become available after the first start. **Settings** shows the state of every tool.

### Update to a newer version

In the project folder:

```bash
git pull
docker compose up -d --build
```

Your settings and results are kept. If you installed from a ZIP, extract the new version to a new folder and copy your `.env` file into it before you start.

## Docker setup

| Task | Command |
| --- | --- |
| Start or update | `docker compose up -d --build` |
| Start with Android and iOS testing | `docker compose --profile mobile up -d --build` |
| Start with the practice site (`http://demo-target:9000`) | `docker compose --profile demo up -d --build` |
| Status | `docker compose ps` |
| Logs | `docker compose logs -f worker api` |
| Stop, keep data | `docker compose --profile mobile --profile demo down` |
| Stop and **delete all data** | `docker compose --profile mobile --profile demo down -v` |

The database needs no manual setup. The `migrate` service creates and updates the tables before the API starts. Data is kept in the `pg`, `data` and `osv` volumes.

## Environment configuration

Settings live in `.env`, which Git ignores. `.env.example` lists every setting. Run `docker compose up -d` after a change.

| Variable | Purpose | Default |
| --- | --- | --- |
| `TUTUSEC_ACCESS_TOKEN` | Token used to sign in | Generated |
| `TUTUSEC_SIGNING_KEY`, `TUTUSEC_RUNNER_SECRET`, `POSTGRES_PASSWORD`, `ZAP_API_KEY`, `MOBSF_API_KEY` | Internal secrets | Generated |
| `WEB_PORT`, `API_PORT` | Ports on this computer, bound to `127.0.0.1` | `8080`, `8000` |
| `TUTUSEC_CORS_ORIGINS` | Websites that may call the API | Local addresses |
| `TUTUSEC_ALLOWED_PRIVATE_TARGETS` | Private `host:port` entries you own and want to test | `demo-target:9000` |
| `TUTUSEC_MAX_UPLOAD_MB` | Largest upload | `200` |
| `TUTUSEC_ENGINE_TIMEOUT_SECONDS` | Time limit for one tool | `900` |
| `TUTUSEC_API_DOCS` | Interactive API documentation, readable without signing in | `false` |

To change `POSTGRES_PASSWORD` after the first start, change it in the database as well.

## Run without Docker

This runs the interface, uploads, findings, reports, Semgrep, OSV-Scanner and the configuration and API file reviews, with SQLite. ZAP, Playwright, axe-core, Schemathesis and MobSF show as not available. **Scanners then read files directly on your computer, without container isolation, so use it only for code you trust.** It needs Python 3.12, Node.js 22 or later, and Linux, macOS or WSL.

Backend, first terminal:

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
python3.12 -m venv .venv-scanners
.venv-scanners/bin/pip install -r requirements-scanners.txt
export TUTUSEC_DATABASE_URL="sqlite:///$PWD/data/tutusec.db" TUTUSEC_DATA_DIR="$PWD/data" TUTUSEC_WORK_DIR="$PWD/data/work"
export TUTUSEC_SEMGREP_BIN="$PWD/.venv-scanners/bin/semgrep" TUTUSEC_OSV_BIN=osv-scanner
export TUTUSEC_ACCESS_TOKEN="$(openssl rand -hex 24)" TUTUSEC_SIGNING_KEY="$(openssl rand -hex 24)"
mkdir -p data
.venv/bin/alembic upgrade head
echo "Access token: $TUTUSEC_ACCESS_TOKEN"
.venv/bin/python -m tutusec.worker &
.venv/bin/uvicorn tutusec.main:app --port 8000
```

Frontend, second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. For dependency tests, install [OSV-Scanner](https://google.github.io/osv-scanner/installation/) so that `osv-scanner` is on your path.

## Scanner configuration

Compose installs and configures every tool. Each one can be turned off under **Settings**.

| Tool | Notes |
| --- | --- |
| Semgrep | 31 bundled rules, plus community rules downloaded when the image is built. The Semgrep Rules License limits the community rules to internal use, so they are not in this repository. Set `SEMGREP_COMMUNITY_RULES=false` to use only the bundled rules. |
| OSV-Scanner | Sends package names and versions to osv.dev. Set `TUTUSEC_OSV_OFFLINE=true` to download the database and check locally. |
| OWASP ZAP | Passive by default. Attack-style requests are a separate choice for each assessment. |
| MobSF | Starts with the `mobile` profile |
| Playwright, axe-core, Schemathesis | Run in the `runner` container |

## AI provider configuration

The AI analyst is optional. Scans work without it. Set one of these in `.env`:

```ini
# Anthropic. The default model is claude-opus-5-6.
TUTUSEC_AI_PROVIDER=anthropic
ANTHROPIC_API_KEY=your-key
```

```ini
# OpenAI. A model name is required.
TUTUSEC_AI_PROVIDER=openai
OPENAI_API_KEY=your-key
TUTUSEC_AI_MODEL=a-model-that-supports-structured-output
```

- The key stays on the server. The frontend never receives it.
- A finding is sent only when you press the button, with values that look like secrets masked.
- The analyst cannot add, remove or re-grade findings. Files and findings it cites that are not in the scanner data are removed.
- The default Anthropic model needs an account with standard 30-day data retention. With a zero-retention agreement, set `TUTUSEC_AI_MODEL=claude-opus-5-5`.
- If the Anthropic model declines a security topic, the API may answer with a fallback model. The analysis shows the model that answered.

## Testing a live address

Add the address on the application's page and publish the verification file it shows. Verification lasts 30 days. During a test, only that exact host and port can be reached. Attack-style and data-changing requests need the extra **Allow active testing** switch.

For an app on your own computer, add `host.docker.internal:3000` (with your port) to `TUTUSEC_ALLOWED_PRIVATE_TARGETS`, restart, then use `http://host.docker.internal:3000` as the address.

## Testing

Backend, with Python 3.12:

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Tests that need Semgrep or OSV-Scanner are skipped when the tool is not installed. Point `TUTUSEC_SEMGREP_BIN` and `TUTUSEC_OSV_BIN` at the programs to include them.

Frontend:

```bash
cd frontend
npm ci
npm test
npm run build
```

End to end, with the Docker stack running:

```bash
cd frontend
npx playwright install chromium
npm run e2e
```

## Deployment

### Frontend on Netlify

The public site shows the landing page, demo recording and documentation. **It cannot scan by itself.** Until it is connected to a running backend, the workspace says so and offers no results.

- **From Git:** `netlify.toml` sets the base folder `frontend`, the command `npm run build` and the publish folder `dist`.
- **By hand:** drop the `dist` folder on <https://app.netlify.com/drop>.

No environment variables or credentials are needed. To connect a backend:

1. Add the Netlify address to `TUTUSEC_CORS_ORIGINS` in the backend's `.env`, for example `https://your-site.netlify.app`, and run `docker compose up -d`.
2. Enter the backend address in the workspace, or put it in `apiBaseUrl` in `config.json` for every visitor. No rebuild is needed.

A Netlify site can use a backend on `http://localhost:8080` only in a browser on that same computer, and some browsers block it. Use <http://localhost:8080> directly if so.

### Backend on a server

GitHub and Netlify do not run the backend. It needs a server with Docker and 8 GB of memory or more.

1. Copy the project to the server and run the installation commands.
2. Keep ports 8000 and 8080 bound to `127.0.0.1`, and put a reverse proxy with HTTPS in front. With Caddy:

   ```
   qa.example.com {
       reverse_proxy 127.0.0.1:8080
   }
   ```

3. Allow uploads of at least `TUTUSEC_MAX_UPLOAD_MB` in the proxy.
4. Back up the `pg` and `data` volumes, and keep `.env` somewhere safe.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Forgot the access token | It is `TUTUSEC_ACCESS_TOKEN` in `.env` |
| Port already in use | Change `WEB_PORT` or `API_PORT` in `.env`, then run `docker compose up -d` |
| ZAP is not answering | Wait a minute after starting. If it stops again, give Docker more memory. |
| No page tests offered | Include your built site (`dist`, `build` or `out`), or add a live address |

More in [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Security considerations

- The platform has one owner and one access token, which gives full control. Do not share it or offer the platform as a public service.
- Use HTTPS outside your own computer.
- Masking of secrets works by pattern. Review a report before you share it.
- Controls and remaining risks are in [docs/SECURITY.md](docs/SECURITY.md). To report a vulnerability in TutuSec QA, follow [SECURITY.md](SECURITY.md).

## Responsible use

- Test only applications and addresses that you own or have written permission to test. Unauthorised testing is illegal in many countries.
- Agree the scope and time with the owner before active testing. It can create or change data.
- Use test accounts, not real customer accounts.
- Automated results do not replace a manual penetration test and cannot show that an application is completely secure.

## Known limitations

- Automated tools miss logic flaws and chained attacks.
- Source projects are not built. Include the built site or a live address to test pages.
- Mobile analysis is static. Encrypted App Store packages give limited results.
- Schemathesis needs a verified live API.
- One assessment runs at a time. Others wait in a queue.
- There are no user accounts, scheduled scans or email alerts.

What has and has not been tested is in [RELEASE-REPORT.md](RELEASE-REPORT.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report defects with the issue form, and never include real scan results or secrets.

## Licence

Copyright 2026 Kolawole Ogundana. Released under the [Apache License 2.0](LICENSE). Keep the [NOTICE](NOTICE) file when you share copies or modified versions. Other people's software keeps its own licence, listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Built by Kolawole Ogundana
