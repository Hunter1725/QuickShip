# Security Controls

## Authentication and authorization

The frontend is an OAuth2/OIDC public client. It uses Authorization Code with PKCE S256 and has no client secret. Access tokens are held in browser session storage by `oidc-client-ts` and sent as bearer tokens over the same-origin API proxy.

The three API services use the shared `quickship_security.oidc` validator. It accepts the explicitly configured signing algorithms (default `RS256`), retrieves signing keys from the configured JWKS URL with a 3-second timeout and 5-minute key-set cache, verifies the JWT signature, exact issuer, expiry and API audience, and requires a subject. Cognito access tokens that omit `aud` are checked against `client_id`. Invalid credentials receive a generic 401; protected routes enforce their scope and return 403 when the grant is absent.

| Operation | Required permission |
| --- | --- |
| Read Orders and Payment read models | `orders:read` |
| Create, edit, submit or cancel Orders | `orders:write` |
| Refund a Payment | `payments:refund` plus a nonblank reason |
| Redrive a DLQ message or invoke local scenario controls | `operations:redrive` plus a nonblank reason for redrive |

The local Keycloak realm is imported from `infrastructure/keycloak/quickship-realm.json`. Its `quickship-ui` client is public, standard flow only, uses PKCE S256, and adds the `quickship-api` audience. The local `quickship-operator` account receives all four permissions for development. Its password and the Keycloak bootstrap password are provided by the ignored `backend/.env`, not the realm file or a container image.

For Cognito or an enterprise IdP, set `OIDC_ISSUER`, `OIDC_AUDIENCE`, and `OIDC_JWKS_URL` for each API service. The issuer must exactly match the token's `iss`. Configure the provider to issue `quickship-api` in `aud`, or use Cognito's API/client identifier in `client_id`. Grant only the required scope or role values. HTTPS is mandatory outside local development.

## Audit and payment data

Ordering records successful create/add/remove/submit/cancel actions with subject, action, Order UUID, reason where applicable, and correlation ID. Payment writes refund audit facts in the same local transaction as the Payment status and outgoing event. The workflow SQLite store records the redrive actor, DLQ, reason and time in the redrive transaction.

Payment API responses expose amounts, currency, status and Order identifiers. Provider and refund references remain internal. QuickShip does not accept, log, or store a primary account number (PAN) or card verification value (CVV).

## Secret handling and logging

- `.env`, service-local `.env`, and `.env.local` files are ignored. Keep actual values in the local ignored file and copy only placeholder values from `.env.example`.
- Docker build context excludes `.env`; Dockerfiles contain no credentials. Compose passes local credentials at runtime.
- `quickship_security.secrets.SecretsProvider` defines the adapter port. `EnvironmentSecretsProvider` is the local adapter. A Secrets Manager or Parameter Store implementation is deferred to the AWS phase.
- Redaction filters scrub bearer strings, compact JWTs, common token/password/secret assignments, interpolation arguments and formatted exception messages.
- Do not add `Authorization`, cookie, password, PAN, CVV, provider request body or secret values to structured log fields.

Redaction is defense in depth. Avoid constructing log messages containing credentials in the first place, and do not serialize raw request headers, OIDC claims, or Payment provider objects.

## Development-only limitations

Keycloak runs in development mode over local HTTP. The sample local operator receives every permission. The internal workflow credential is shared among local services. These settings support the local exercise only; production must use HTTPS, least-privilege service identity, a managed secret source, production-grade identity-provider policy and centralized audit storage.
