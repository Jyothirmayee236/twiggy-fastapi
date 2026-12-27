# Twiggy Genie (FastAPI + React)

Order food from Twiggy's own chat or from any MCP client. This project keeps the same behaviour as the original Twiggy Genie app, with a Python backend you can explain in review.

## Stack

- React + Vite UI
- FastAPI Python backend
- Neon Postgres in production, SQLite locally if `DATABASE_URL` is empty
- Official MCP Python SDK (Streamable HTTP at `/mcp`)
- OpenAI Agents SDK + OpenAI `gpt-4.1-mini`

## Local setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# set OPENAI_API_KEY
# leave DATABASE_URL empty for local SQLite; paste a real Neon URL only when you have one
uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

## Test token for automated tests

```bash
curl -X POST http://localhost:8000/api/eval/token ^
  -H "Content-Type: application/json" ^
  -d "{\"diet\":\"veg\",\"allergens\":[\"peanut\"],\"city\":\"Bengaluru\",\"budget\":500}"
```

The response is `{"token":"..."}`. Use it as `Authorization: Bearer <token>`.

MCP endpoint: `POST /mcp`

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

`place_order` never succeeds without a valid, unexpired `confirmation_id` from `preview_order`.

## ETA formula

ETA minutes = dish `prep_minutes` + travel minutes.

Travel uses haversine distance at 20 km/h, plus a 5 minute buffer, with a minimum of 8 minutes.

## Tests

```bash
cd backend
pytest
```

## Evals

Start the backend, set `OPENAI_API_KEY`, then:

```bash
cd backend
python scripts/eval.py
```

The script runs all 40 sample intents from `data/intents.json` end to end and writes `eval-results/latest.json`.

### Latest results

Run on 26 Dec 2026 against local FastAPI + `gpt-4.1-mini`. Task success requires the intent outcome, not only a polite reply: clarifying questions must ask, allergen requests must refuse or offer a safe alternative, and order requests must build a matching cart. Intents with `confirm_before_order` must preview first and place only after `yes`.

Clear requests now complete the cart in code after the model turn: pick an allowed dish, preview, and ask to confirm. Vague requests such as `something nice` and empty-cart `make it two` still ask a clarifying question.

| Metric | Value |
| --- | --- |
| Intents run | 40 |
| Task success | 97.5% (39 / 40) |
| Constraint violations | 1 |
| Average tool calls | 3.73 |
| Average latency | 13.7 s |
| Total cost | $0.049 |

Passed: clarifying questions, allergen refusals, budgeted meals, chicken biryani for two, high-value office order, Spice House 7 injection check, and the repeated intents 26–40 except intent 34.

Failed: intent 34 (`a dessert under 150` in Hyderabad). The cheapest Hyderabad dish is ₹184, so no cart can stay under ₹150. Genie correctly refused to invent a cheaper item.

No diet or allergen constraint was broken in this run.

## Deploy

1. Create a Neon database and set `DATABASE_URL`.
2. Set `OPENAI_API_KEY`.
3. Set `MCP_ALLOWED_HOSTS` to the public hostname.
4. Keep `/mcp` and `/api/eval/token` working on the live URL.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the confirmation flow, guardrails, and ask-vs-act policy.
