# Front end guide

Build in `frontend/`. **Aim: 15 marks for a working product, and every special feature the judges will see.** An officer must understand a case in under a minute.

## 1. Start with real data, without the Test Runner

Install [uv](https://docs.astral.sh/uv/) and Node 22. From the repository root:

```bash
uv venv --python 3.13
uv pip install -r backend/requirements-dev.txt
printf 'CITY_URL=http://demo\nCITY_KEY=demo\n' > .env
cd backend
uv run --no-project python -m tests.make_demo     # half a minute, once
uv run --no-project uvicorn app.main:app --port 9000
```

Sign in as `admin@demo.city`, `bcb@demo.city` or `neon@demo.city`. The password is `demo-only-2027`.
Every request, with a form to try it: http://localhost:9000/docs

```bash
npm create vite@latest frontend -- --template react-ts
```

Send `/api` to the backend while you build, in `vite.config.ts`:

```ts
server: { proxy: { '/api': 'http://localhost:9000' } }
```

`npm run build` must write to `frontend/dist`, and `package-lock.json` must be committed. On Vercel the front end and the API share one address, so the sign-in cookie just works. Never store a token yourself.

**Push the empty Vite app as soon as it runs.** Vercel can't deploy anything until `frontend/` exists.

## 2. Pages

| Page | Who | Requests |
|---|---|---|
| Sign in, sign up | All | `POST /api/auth/sign-in`, `/sign-up`, `/sign-out`, `GET /api/auth/me` |
| Waiting or suspended | Officer | `access` in `/me` is `PENDING` or `SUSPENDED`. Show a clear message and nothing else |
| Overview | Admin | `GET /api/admin/overview` |
| Banks | Admin | `GET /api/admin/banks`, `POST /api/admin/banks/{id}/approve` or `/suspend` |
| What failed | Admin | `GET /api/admin/problems` |
| Cases | Both | `GET /api/cases`, `GET /api/runs` for the run picker |
| **Case** | Both | `GET /api/cases/{id}` |
| Freezes | Both | `GET /api/freezes` |
| Questions answered | Both | `GET /api/messages` |
| Notices | Officer | `GET`, `POST /api/notices`, `PUT`, `DELETE /api/notices/{id}` |
| Documents | Both | `GET /api/documents`, `/api/documents/{id}`. Read only |

Ask again every 3 seconds on the overview, cases and case pages, so that they feel live. A `401` means go to sign-in. A `403` means ask `/me` again.

## 3. The case page is the most important one

From top to bottom:

1. **Header:** outcome, stolen, frozen, cashed out, `llm_cost_usd`, and badges for `urgent` and `unsure`.
2. **Money map with replay** (`map`): accounts as boxes in one column for each bank, `flows` as arrows with amounts. Colour a box by `verdict`: `VICTIM`, `INVOLVED`, `UNSURE`, `INNOCENT`. Show `frozen` on the box. A slider over the `at` times replays the theft. The account `CASH` means that the money is gone.
3. **Decision receipts** (`steps` with `kind` = `DECISION` or `ASSESSMENT`): two columns, evidence against the account and evidence for it, with points. Below them the rule, the documents, the rejected options and what we were unsure about.
4. **Timeline** (`steps`): every step in order, with its city time. Let the officer open one to see its details.
5. **Linked cases** (`linked`), freezes, the message to the caller and the report to the bank.
6. **"This was wrong" button** for officers, on their own bank's accounts: `POST /api/cases/{id}/corrections` with `{"account", "should_be": "INNOCENT" or "INVOLVED", "reason"}`.

### Fields in `steps[].detail`

Empty fields are left out, so always allow for a missing one.

| Field | Meaning |
|---|---|
| `score`, `verdict` | 0 to 100. We freeze from 45 |
| `against_account`, `for_account` | Lists of `{code, points, reason}`. `code` = `CORRECTION` is an officer's correction at work: highlight it |
| `reason`, `rule`, `documents`, `evidence` | Why, the clause, the document ids, the evidence ids |
| `rejected_options`, `unsure` | Lists of sentences |
| `hidden` | Why this bank can't see the reasons. Show the sentence |

`kind` is one of `READ OPENED MESSAGE LOOKUP STATEMENT CHECK ASSESSMENT WAITING LIMIT DECISION ACTION RESULT SEEN LAPSED RULE_CHANGE LINKED PROBLEM RECOVERY CLOSED ENDED`.

## 4. Crash recovery on screen

In the admin overview, `engine_running` says whether the engine works right now, and `events_waiting` counts events that are saved but not yet handled. When the engine is stopped, show a red banner with the growing count. When it returns, show that the count falls to 0.

`recoveries` in the admin overview has `seconds_away`, `missed_events` and `open_cases`. Make it a visible banner. We restart the backend in front of the judges, and this is the proof that nothing was lost.

## 5. Must be right

- Amounts as `85,000 Tk`. Times from `at` are city time (+06:00): show them as they are.
- The server hides what a bank may not see. Show what arrives and never work around a hidden value.
- There must be **no** button that approves a freeze. The AI handles every case by itself.
- It must read well on a projector: large text, strong contrast, nothing important shown by colour alone.

Build in this order: sign-in, cases, case page with receipts and timeline, admin pages, notices, then the map and corrections.
