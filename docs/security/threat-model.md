# QuickShip STRIDE Threat Model

## Scope and assets

This model covers the local full-stack deployment, its Ordering and Payment APIs, the local workflow worker and DLQs, Keycloak, PostgreSQL databases, Redis read cache, browser tokens, service credentials, event envelopes, audit rows and container images. AWS deployment, Kubernetes and CI/CD are outside this phase.

Trust boundaries are the browser-to-API boundary, API-to-identity-provider JWKS fetches, service-to-service callbacks, the local event ingress, each service's database, and the Docker host. Domain objects remain framework independent. The API and worker adapters own authentication and authorization.

## STRIDE analysis

| Threat | Example attack and impact | Current controls | Residual risk / next work |
| --- | --- | --- | --- |
| **Spoofing** | A caller forges a subject or replays a fabricated token to read Orders or operate a service. | APIs require a bearer JWT; signature, issuer, expiry and audience are verified with a pinned algorithm and cached JWKS keys. Missing or invalid tokens return 401. Browser login uses Authorization Code with PKCE. | Local HTTP is for development. Production must use HTTPS, rotate signing keys, configure exact issuer/audience values, and map provider identities consistently. |
| **Tampering** | A malicious producer changes `OrderSubmitted` data, or modifies a queued event to trigger a duplicate refund or inventory action. | Event ingress requires the private workflow credential and validates event schema. Consumers retain idempotency keys; Payment has unique Order/provider idempotency constraints; refunds use stable provider keys. | The local SQLite bus does not cryptographically sign stored envelopes. Production needs tightly scoped broker IAM, TLS, event schema compatibility controls, and integrity monitoring. Exactly-once delivery is not assumed. |
| **Repudiation** | An operator denies requesting a refund or retrying a poison message. | Refund and redrive require a privileged OAuth grant and a reason. Payment and workflow persist the actor subject, action, resource, reason and timestamp. Order writes also record actor and correlation ID in the Ordering database. | Local database administrators can edit these rows. Production should export audit records to access-controlled, append-only storage and alert on privileged operations. |
| **Information disclosure** | A log, API response, image layer or committed environment file exposes bearer tokens, provider details, card data or credentials. | Logs redact bearer values, JWT strings, common token/password/secret assignments and formatted exceptions. Payment responses omit provider and refund references. PAN and CVV are not collected or stored. `.env` files are ignored and excluded from Docker build context. | Browser OIDC state uses session storage, so an XSS flaw could expose a live token. Production should enforce HTTPS, a restrictive CSP, short access-token lifetimes, and an approved browser session design. |
| **Denial of service** | Invalid JWTs cause repeated JWKS fetches, or a poison message occupies a worker forever. | JWKS retrieval has a 3-second timeout and a bounded in-process cache. Queue retries are bounded and poison events enter dedicated DLQs. Input reasons and event schema fields have size limits. | General API rate limits, body-size limits, worker concurrency quotas and operational queue alarms are not implemented in this phase. |
| **Elevation of privilege** | A read-only user invokes refund or DLQ redrive, or gains access through an overly broad scope mapping. | Every protected endpoint checks its required scope. Refund requires `payments:refund`; redrive and local scenario controls require `operations:redrive`. Local Keycloak assigns grants as realm roles; the API does not trust browser-side controls. | Production identity-provider role-to-scope mappings must be reviewed and tested. The local shared workflow token is a single runtime secret and should be replaced with workload identity in a later deployment phase. |

## Priority scenarios

1. **Duplicate payment:** at-least-once messages are expected. Payment deduplicates `(consumer_name, event_id)`, enforces one Payment per Order, and sends stable provider idempotency keys. A provider timeout is retried with the same key.
2. **Unauthorized refund:** API authorization runs before the handler; the refund path requires `payments:refund`, an authenticated subject and nonblank reason. The actor/reason audit row commits with Payment state and the outgoing event.
3. **Event tampering:** only the internal publisher credential can call local event ingress. Envelope schema and event IDs are checked, and consumers use idempotency. The local transport does not sign each stored message; broker IAM and transport integrity are production requirements.
4. **Secret leakage / sensitive logging:** no API token is intentionally logged, log handlers redact common credential forms, local environment files are ignored, and the Payment read schema excludes provider references. PAN/CVV fields do not exist in the model or API.
5. **Worker denial of service:** retries are bounded and DLQs isolate poison messages; the current local worker still has no per-tenant rate limit or resource quota.
6. **Privilege escalation:** scope checks are server-side and redrive/refund reasons are mandatory. Privileged local demo permissions are intentionally broad for learning and must not be copied into production.
7. **Dependency compromise:** `pip-audit`, Semgrep and Trivy are available for local checks. Version ranges are not a lockfile; CI dependency pinning and provenance are deferred.
8. **Malicious container image:** Trivy image scanning is provided. Image signing, digest promotion, provenance verification and admission policies are not implemented because deployment and CI/CD are deferred.

## Assumptions

- Access tokens are signed JWTs with `iss`, `sub`, `iat`, `exp`, and either `aud` or Cognito `client_id`.
- Providers publish a JWKS endpoint reachable by the API. Local HTTP is restricted to the developer machine and Docker network.
- `scope`, `scp`, or the Keycloak `realm_access.roles` claim contains the exact QuickShip permissions.
- Audit `actor_id` stores the identity-provider subject, not the bearer token or profile claims.
