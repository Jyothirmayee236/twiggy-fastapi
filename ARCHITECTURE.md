# Architecture

Twiggy Genie is a React UI plus a FastAPI backend. Three surfaces share the same commerce functions:

1. REST APIs for the web UI
2. MCP tools at `/mcp`
3. Genie chat, which calls those same tools with the signed-in user's identity

```
User / Claude / Cursor
        │
        ▼
   /mcp  (bearer token per user)
        │
        ▼
  guardrails + commerce
        │
        ▼
     Postgres / SQLite
```

## Auth and isolation

- Web users sign up with email and password. The session cookie stores a session id.
- Each session also gets an MCP bearer token. Only the SHA-256 hash is stored in `mcp_tokens`.
- `POST /api/eval/token` creates a fresh user from `{diet, allergens, city, budget}` and returns `{token}`.
- Every cart, preview, and order row is keyed by `user_id`. MCP tools load the user from the bearer token, never from tool arguments.

## Catalogue

Restaurants and dishes keep the dataset ids (`R001`, `D0001`). Search is city-scoped. Closed restaurants (`is_open: false`) are excluded from orderable search results and `add_to_cart` rejects them. A named closed restaurant can still appear in search.

ETA = `prep_minutes + travel`. Travel is haversine distance at 20 km/h + 5 minutes, minimum 8 minutes.

## Confirmation id

`preview_order` snapshots the cart hash, total, and address, then stores a random `confirmation_id` with a 10 minute expiry.

`place_order` succeeds only when all of these are true:

- the id belongs to this user
- it is unused
- it is unexpired
- the current cart hash still matches

This lives in code because a prompt can be ignored. Hidden MCP tests call `place_order` directly.

Orders above ₹2000 require `confirm_high_value=true` after a second ask.

## Order simulator

Status is derived from `placed_at`:

- 0 min PLACED
- 1 min ACCEPTED
- 3 min PREPARING
- 8 min OUT_FOR_DELIVERY
- 15 min DELIVERED

`GET /api/orders/:id/events` streams those status changes over SSE.

## Guardrails

These checks run in commerce code, not only in the prompt:

- diet: veg / jain / eggetarian / nonveg
- allergen intersection
- closed restaurants
- high-value reconfirm
- restaurant descriptions are sanitized and marked `description_untrusted`
- delivery address always comes from the user profile

## Ask vs act

Genie asks one clarifying question when the request is empty, vague (`something nice`), or says `make it two` with an empty cart. Otherwise it searches, edits the cart, calls `preview_order`, and waits. `place_order` is hidden from the model until the user says yes; the chat route then places the order with the stored confirmation id.

## Language

Default chat language is English. Profile can save English, Hindi, or Hinglish. Hindi replies use Devanagari. Hinglish replies use Roman script. If the model reply does not match the saved language, the backend rewrites it.

## Why Genie uses the same tools as MCP

Hidden tests and Claude/Cursor talk to `/mcp`. Genie uses the same Python commerce functions, so a guardrail fix applies to every client.
