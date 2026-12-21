# Ask FeedForm: Phase 0 assessment and plan

Status: **awaiting approval.** No application code has changed. Based on commit `b56e509`.

## 1. Current architecture
- React + TypeScript + Vite behind nginx (`/api` proxied, CSP `connect-src 'self'`); FastAPI; PostgreSQL via SQLAlchemy. Docker Compose: `db`, `backend`, `frontend`.
- Routers in `app/api/v1/` call services in `app/services/`; calculations live in `app/domain/`.
- Roles: viewer < nutritionist < admin (`app/api/access.py`). Every route declares one; a test fails for an unguarded route. Non-GET requests need `X-FeedForm-Client: 1`.
- Audit trail records successful changes on routes needing nutritionist or higher.
- Frontend: `navigation.ts`, `features/*`, all API calls in `api/client.ts` and `api/endpoints.ts`.

## 2. What the assistant can read
| Topic | Existing source |
|---|---|
| Ingredients, categories, nutrients | `ingredient_service`, `GET /ingredients`, `/nutrients`, `/ingredient-categories` |
| Suppliers and prices | `supplier_service`, `price_service`, `price_resolution_service`, `price_comparison_service` |
| Specifications | `specification_service` |
| Formulations and reports | `formulation_service`, `report_service` |
| Optimisation runs | `optimisation_service.read` and `list_runs` (input and result snapshots are stored) |

Optimiser statuses: `optimal`, `infeasible`, `unbounded`, `missing_data`, `solver_error`, `rounding_failed`. Results carry nutrient margins, ingredient limits, missing data and, for infeasible runs, `diagnosis` (`domain/optimisation/diagnosis.py`).

## 3. Gaps found
1. **No user guide.** `docs/` is written for developers. Phase 2 must first write `docs/USER_GUIDE.md`, checked against the screens; only it and `FORMULATION_METHODOLOGY.md` should be indexed.
2. **No shadow prices.** "Why was soybean meal selected?" can be answered with its price, nutrients and the limits that bind, not with a proven cause. The assistant must say so.
3. **Runs have no owner.** "My latest result" can only mean the latest run by anyone. Recommended: say that; add ownership later if needed.
4. **"Cheapest protein"** needs cost per kg of crude protein = price per kg / (CP% / 100). This goes in tested backend code, never the LLM.
5. `httpx` is a development dependency only; it moves to `requirements.txt` in Phase 1.

## 4. Proposed design
```
React chat -> POST /assistant/chat (FastAPI, signed in)
                 1. choose an intent from a fixed list
                 2. retrieve: guide passages | a run | an approved read
                 3. LLM words the answer from that material only
                 4. return answer + sources + data dates
```
- The LLM gets no SQL, no URLs, no tools that write. Its intent choice is validated against the list; anything else becomes "I can't answer that".
- Figures are also returned as structured data and shown beside the text, so a wording error is visible.
- The database session is closed before waiting for the model. Concurrent model calls are capped.
- Retrieval: keyword (BM25-style) search in memory. No vector database unless testing shows it is needed.
- History is kept in the browser and sent with each question (length capped). Nothing is stored.

### Endpoints (all need at least viewer)
- `GET /assistant/health` (Phase 1)
- `POST /assistant/chat` (Phase 2, extended in 3 and 4)

### Files
New: `backend/app/assistant/` (`client.py`, `intents.py`, `retrieval.py`, `operations.py`, `prompts.py`, `service.py`), `api/v1/assistant.py`, `schemas/assistant.py`, tests; `frontend/src/features/assistant/`; `docs/USER_GUIDE.md`.
Changed: `core/config.py`, `api/v1/router.py`, `requirements.txt`, `.env.example`, `docker-compose.yml`, `navigation.ts`, `App.tsx`, `api/endpoints.ts`, `types/api.ts`, `styles.css`, docs. Calculation and optimiser engines: unchanged. Database: no changes planned.

## 5. Connecting to the local LLM
The team's server notes (15 November 2026) describe an existing HTTPS endpoint for Ollama with an OpenAI-compatible API and a bearer token. **Recommended: use it.** No tunnel, no new open port and no change to the model server. It replaces the SSH tunnel proposed in the first draft.

- Call `/v1/chat/completions` from the backend only. The token stays in the server's `.env`.
- Settings: `ASSISTANT_ENABLED` (default off), `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT_SECONDS`.
- The notes say the token appeared in screenshots and should be rotated. Do that first, ideally with a separate token for FeedForm.
- The endpoint is shared, so the administrator should agree to FeedForm using it.
- Model: the notes name `llama3.2` as provisioned. Compare it with the other installed models on the same questions before choosing.
- Still to check: that the FeedForm VM can reach the endpoint.

## 6. Security and permissions
- Same session, roles and client header as the rest of the API. Reads go through existing services with the person's role; no user, session or audit data is exposed.
- Retrieved text and database text (names, notes) are untrusted: passed as data, length-limited. The real protection is that no write path exists.
- Model output is shown as plain text.
- Question length and rate are limited per person. Questions and answers are not logged.
- If the model is down, the assistant says so and everything else works.

## 7. Testing
A fake model server for CI: success, unavailable, timeout, bad reply, auth failure, missing settings, secret leakage. Fixed question sets for retrieval and intent choice. Explanations checked against real solver outputs for every status. Role, injection and "nothing changed in the database" tests. A separate manual run against the real model. Existing suites must stay green.

## 8. Risks
| Risk | Answer |
|---|---|
| Model states a wrong figure | Show source figures; check numbers in the reply against them |
| Slow replies on a phone | Timeout, loading state, short answers |
| Small model picks the wrong intent | Fixed list, suggested questions, honest refusal |
| Model endpoint unreachable | Health check; assistant off, app unaffected |
| Little data yet | Answers state what is missing |

## 9. Needed before Phase 1
1. Token rotated, and permission to use the shared endpoint.
2. A successful test call from the FeedForm VM, showing the model list.
3. Approve this plan.

## 10. Phase 2 split (documentation questions)
Phase 2 is delivered in small steps. Each step is reported and waits for approval. None changes the calculation or optimiser engines, and none needs a database change.

| Step | Content | Needs the model server |
|---|---|---|
| 2A | `docs/USER_GUIDE.md`, written from the screens and checked against the code. Documentation only. | No |
| 2B | Retrieval: split `USER_GUIDE.md` and `FORMULATION_METHODOLOGY.md` into passages and search them by keyword (BM25-style, in memory). A fixed question set tests it. No model call, no endpoint. | No |
| 2C | `POST /assistant/chat` for guide questions only: prompt, intent check, answer with sources, per-person limits, concurrency cap. Tested against the fake model server. | No (fake server) |
| 2D | Chat screen: menu item, suggested questions, history kept in the browser, sources shown under each answer. | No |
| 2E | Manual run against the real model, model comparison on the same questions, Phase 2 report. | Yes |

The assistant stays off by default until 2E passes on the server.

Note for 2C: the backend image is built from `backend/` only, so it cannot see `docs/`. 2C does this by mounting `docs/` read-only at `/docs` in `docker-compose.yml`.
