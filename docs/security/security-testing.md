# Security Testing

Run these commands from the repository root. They are local developer checks; no CI/CD workflow is added in Phase 10.

## Install tools

Linux/macOS:

```sh
python -m pip install -e "./security[dev]"
python -m pip install -r security/requirements-tools.txt
```

Windows PowerShell:

```powershell
python -m pip install -e "./security[dev]"
python -m pip install -r security/requirements-tools.txt
```

Install Docker, Trivy and Gitleaks separately using their official installation instructions. The Trivy and ZAP checks below use Docker images.

## Automated tests

```sh
python -m pytest security/tests
python -m pytest -c backend/pytest-postgres.ini
python -m pytest -c payment/pyproject.toml payment/tests
python -m pytest -c payment/pytest-postgres.ini payment/tests
python -m pytest -c workflow/pyproject.toml workflow/tests
```

The token tests generate ephemeral RSA keys locally; they do not contact an identity provider. They cover missing tokens at service endpoints, valid signatures, invalid signatures, expired tokens, wrong issuer/audience, scope denial, authorized/unauthorized refund, authorized/unauthorized redrive, required reasons, actor-attributed audits, and log redaction. PostgreSQL integration tests require the Compose databases.

## Static and supply-chain scans

```sh
make security-bandit
make security-semgrep
make security-pip-audit
make security-trivy-fs
make security-gitleaks
```

PowerShell equivalents:

```powershell
bandit -r backend/quickship backend/shared payment/payment_service workflow/local_workflow
semgrep scan --config auto backend payment workflow frontend
pip-audit backend
pip-audit payment
pip-audit workflow
pip-audit security
trivy fs --scanners vuln,misconfig,secret --skip-files '**/.env' --skip-dirs .git,frontend/node_modules,.venv .
gitleaks git --redact .
```

Trivy skips `.env` files so this command does not scan or print local runtime credentials. Gitleaks scans Git history and redacts findings in output. Review and resolve findings before treating a scan as clean.

## Container and web scans

Build the local images first, then scan them:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml build ordering payment local-workflow frontend
trivy image quickship-ordering:latest
trivy image quickship-payment:latest
trivy image quickship-local-workflow:latest
trivy image quickship-frontend:latest
```

PowerShell uses the same commands. Start the local stack before running a ZAP baseline scan against the frontend. Linux/macOS:

```sh
docker run --rm -t --add-host=host.docker.internal:host-gateway ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t http://host.docker.internal:5173
```

PowerShell:

```powershell
docker run --rm -t --add-host=host.docker.internal:host-gateway ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t http://host.docker.internal:5173
```

The ZAP baseline performs a short spider and passive checks; it is not an authenticated scan or an active penetration test. A normal authenticated browser session is not configured for ZAP in this phase.

## Expected results and limitations

- `pytest` returns exit code 0 when test assertions pass.
- Bandit and Semgrep report findings by path/rule; review severity and data flow instead of suppressing a result without justification.
- `pip-audit` returns a nonzero result for known dependency advisories.
- Trivy reports vulnerabilities, misconfiguration and exposed secrets found by its selected scanners. Trivy needs registry access to refresh vulnerability data and Docker for image scans.
- Gitleaks returns nonzero when secrets are detected in Git history.
- ZAP baseline may report warnings and return a nonzero status according to its rule defaults. Triage them; the baseline does not exploit issues.

These checks do not prove the application is secure. Image signing, dependency lockfiles/provenance, authenticated dynamic scanning, rate limits, TLS, centralized alerting and production secrets integration remain deferred.
