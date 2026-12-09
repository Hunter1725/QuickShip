# QuickShip frontend

The React and TypeScript application provides local order operations, live order tracking, and development-only fulfillment scenario controls. It uses the existing Ordering and Payment APIs and the local workflow read/control API. API transport types in `src/api/types.ts` are aligned with `docs/api/openapi.yaml` and Payment's FastAPI response schema.

## Prerequisites

- Node.js 22.12 or later and npm 10 or later for host development (Vite 8 requires Node 20.19+ or 22.12+).
- Docker Engine and Docker Compose v2 for the complete local stack and containerized browser tests.
- The backend's local environment: `backend/.env` copied from `backend/.env.example`.

## Environment

Copy `.env.example` to `.env` for host-based Vite development. The `VITE_*` values are public API/issuer URLs and client ID; they must never contain credentials, tokens, or other secrets. The browser uses OIDC Authorization Code with PKCE S256 and session storage managed by `oidc-client-ts`.

Linux/macOS:

```sh
cp .env.example .env
npm ci
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
npm ci
```

Vite proxies the relative paths to the local Ordering, Payment, and workflow services. Set `ORDERING_PROXY_TARGET`, `PAYMENT_PROXY_TARGET`, or `WORKFLOW_PROXY_TARGET` in `.env` only when those services run at different addresses.

## Local startup

Start the backend services from the repository root:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up -d keycloak ordering payment local-workflow
```

Then start Vite from `frontend/`:

```sh
npm run dev
```

Open `http://localhost:5173` and sign in through Keycloak at `http://localhost:8081`. Use the local `quickship-operator` account; its password is the `QUICKSHIP_DEMO_PASSWORD` value in `backend/.env`. The app proxies APIs same-origin and adds the current access token. No client secret is used in the browser.

## Docker startup

From the repository root, start the full application:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml up --build -d
```

The frontend is available at `http://localhost:5173`. Its unprivileged Nginx container proxies only to the Ordering, Payment, and local workflow APIs. Compose places it on a separate frontend network; the databases remain on their service-specific private networks.

Stop services without deleting data:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml down
```

## Tests and validation

Run component tests, production build, and Playwright tests on a host with Node 22:

```sh
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

Playwright's browser flows require Ordering, Payment, and local workflow services. They create new local orders and exercise confirmation, payment rejection, and inventory failure/refund.

Run the browser tests in the pinned Playwright container from the repository root:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml --profile test run --build --rm frontend-e2e
```

Backend regressions:

```sh
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm ordering python -m pytest -q
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm ordering python -m pytest -c pytest-postgres.ini -q
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm payment python -m pytest -c pyproject.toml -q
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --rm payment python -m pytest -c pytest-postgres.ini -q
docker compose --env-file backend/.env -f infrastructure/docker/docker-compose.yml run --build --rm workflow-test
```

## User flows

- **Order board:** inspect the 50 most recently updated orders, search by order number/ID/customer ID, and filter by lifecycle status.
- **Create order:** validate a UUID customer, currency, and delivery address before creating a draft.
- **Order detail:** add or remove draft items, review the subtotal and address, then submit or cancel the draft with a reason.
- **Tracking:** while processing, poll the Order API every 1.5 seconds and stop after `CONFIRMED` or `CANCELLED`. Payment and saga details use their own read APIs.
- **Failure outcomes:** display saga milestones, payment status, and the failure/cancellation explanation.
- **Development scenarios:** a build-time `VITE_SHOW_DEV_CONTROLS=true` flag reveals deterministic payment rejection, inventory failure, and shipment failure controls on draft orders. Disable the flag outside local development.

## Limitations

- The Order list is a bounded recent list, not a customer-scoped or cursor-paginated production search.
- Cancellation is offered on drafts. Processing cancellation is not exposed because the local workflow does not yet define user-initiated compensation semantics for every in-flight step.
- The browser uses the configured OIDC provider with Authorization Code and PKCE. The Compose Keycloak realm supplies a local operator; production can point the same settings at Cognito or an enterprise issuer.
- Scenario controls require the `operations:redrive` scope and are intended for local development only.
- Payment and workflow requests are same-origin proxied by Vite/Nginx. For a different deployment topology, configure proxy routes and public `VITE_*_API_BASE_URL` values together.
