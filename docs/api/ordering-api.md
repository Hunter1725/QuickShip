# QuickShip Ordering API

## Scope

The versioned API is served below `/api/v1`. Views validate transport input with DRF serializers and call the Ordering application handlers. Reads use the application `GetOrderHandler`. The presentation package does not query Django ORM models directly.

| Method | Path | Result |
| --- | --- | --- |
| `GET` | `/api/v1/orders?limit=50` | Return up to 100 recent orders for the order board. |
| `POST` | `/api/v1/orders` | Create a draft order; returns `201 Created` and `Location`. |
| `POST` | `/api/v1/orders/{order_id}/items` | Add a Catalog product snapshot; returns the updated order. |
| `DELETE` | `/api/v1/orders/{order_id}/items/{item_id}` | Remove the matching line; returns the updated order. |
| `POST` | `/api/v1/orders/{order_id}/submit` | Submit the order; returns `202 Accepted` and `Location`. |
| `POST` | `/api/v1/orders/{order_id}/cancel` | Cancel with a reason; returns `202 Accepted` and `Location`. |
| `GET` | `/api/v1/orders/{order_id}` | Return an explicit order read representation. |

Identifiers in paths and bodies are UUIDs. Money is represented as `{ "amount": "19.99", "currency": "USD" }`; the amount is a JSON string so decimal precision is retained.

The order list accepts an optional `limit` query parameter from 1 to 100 (default 50) and returns `{ "count": 1, "orders": [...] }`. It is intended for the local operations screen; customer authorization and cursor pagination are deferred.

## Development access and Catalog snapshots

The versioned API requires an OIDC bearer access token. Reads require `orders:read`; writes require `orders:write`. Local credentials and Keycloak startup are documented in the root README. Tests use an explicitly forced test principal; local application settings have no anonymous bypass.

The Ordering application requires a `CatalogReader` for the add-item use case. Until the Catalog context is implemented, local settings can provide a static development snapshot through `QUICKSHIP_DEVELOPMENT_CATALOG`. The example `.env.example` contains one sample product. The API accepts only product ID and quantity; it does not accept a client-supplied name or price. This lookup is development-only and is not a Catalog service implementation.

If `backend/.env` was created before Phase 10, add the OIDC issuer, audience, JWKS URL, and local Keycloak runtime values from `backend/.env.example`. Keep actual credentials in the ignored environment file.

## Problem Details errors

Errors use `application/problem+json` with `type`, `title`, `status`, `detail`, `instance`, and `correlation_id`. Serializer validation failures also include an `errors` extension keyed by field. The response always carries `X-Correlation-ID`; a valid incoming ID is propagated and an ID is generated when missing or malformed.

| Status | Use |
| --- | --- |
| `400` | Invalid request payload or business input. |
| `401` | Bearer access token is missing, expired, or invalid. |
| `403` | Authenticated token does not include the required scope. |
| `404` | Order, product snapshot, item, or API route was not found. |
| `409` | Current order state prevents the requested operation or optimistic locking detects a concurrent update. |
| `500` | Unexpected error; internal details are logged and not returned. |

## Curl examples

Start the local Docker stack and sign in through the frontend first. For direct calls, obtain an access token from the configured identity provider; do not save it in shell history or logs. For Linux/macOS, prompt for the token and set the API root:

```sh
API=http://127.0.0.1:8000/api/v1
read -rsp "OIDC access token: " ACCESS_TOKEN; echo
curl -i "$API/orders?limit=50" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -i -X POST "$API/orders" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"customer_id":"eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee","currency":"USD","shipping_address":{"recipient_name":"Mina Nguyen","line1":"12 Tran Hung Dao","city":"Da Nang","postal_code":"550000","country_code":"VN"}}'
```

In PowerShell:

```powershell
$Api = "http://127.0.0.1:8000/api/v1"
$SecureToken = Read-Host "OIDC access token" -AsSecureString
$Token = [System.Net.NetworkCredential]::new("", $SecureToken).Password
$Headers = @{ Authorization = "Bearer $Token" }
$OrderBody = @{
    customer_id = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
    currency = "USD"
    shipping_address = @{
        recipient_name = "Mina Nguyen"
        line1 = "12 Tran Hung Dao"
        city = "Da Nang"
        postal_code = "550000"
        country_code = "VN"
    }
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri "$Api/orders" -Headers $Headers -ContentType "application/json" -Body $OrderBody
```

The response contains `order_id`; use that value as `$OrderId` below (or `ORDER_ID` in a POSIX shell). The example product UUID is configured in `.env.example`.

```sh
curl -i -X POST "$API/orders/$ORDER_ID/items" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"product_id":"00000000-0000-4000-8000-000000000001","quantity":2}'
curl -i "$API/orders/$ORDER_ID" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -i -X DELETE "$API/orders/$ORDER_ID/items/$ITEM_ID" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -i -X POST "$API/orders/$ORDER_ID/submit" -H "Authorization: Bearer $ACCESS_TOKEN"
curl -i -X POST "$API/orders/$ORDER_ID/cancel" -H "Authorization: Bearer $ACCESS_TOKEN" -H 'Content-Type: application/json' -d '{"reason":"Customer changed their mind"}'
```

For PowerShell, use the same endpoints with `Invoke-RestMethod -Headers $Headers`; pass JSON bodies through `ConvertTo-Json` as shown for order creation. Submit and cancel return `202` and a `Location` header for the order resource. Remove the in-memory `$Token` variable when finished.

When finished in a POSIX shell, run `unset ACCESS_TOKEN`.

## OpenAPI and Swagger UI

With the Docker stack running, open [Swagger UI](http://127.0.0.1:8000/api/v1/docs) or fetch the live OpenAPI document from `http://127.0.0.1:8000/api/v1/schema`. Swagger UI assets are packaged locally by `drf-spectacular-sidecar`.

Regenerate the committed YAML schema from the repository root:

```sh
make docker-openapi
```

On a host with the backend development environment installed, use `make openapi`. These Make targets work on Windows where GNU Make is installed. The generated contract is [openapi.yaml](openapi.yaml).
