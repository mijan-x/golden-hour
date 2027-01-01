# Golden Hour

One service for the five banks of Byte City. It reads a customer's message, follows stolen money from bank to bank, freezes what the evidence and the right bank's rule allow, and records why. Nobody has to click.

**Team JU_Segfault · RUET CSE Fest 2K27, Byte City AI Hackathon, Mission 02**

### **[Open the live site](https://golden-hour-pied.vercel.app)**

![The sign-in page](docs/images/sign-in.jpg)

## Links

| | |
|---|---|
| Website | https://golden-hour-pied.vercel.app |
| Event API | `POST https://golden-hour-pied.vercel.app/events` |
| Is it running? | https://golden-hour-pied.vercel.app/api/health |
| Code | https://github.com/mijan-x/golden-hour |
| Run it and test it | [docs/TESTING.md](docs/TESTING.md) |
| Deploy, stop and restart | [docs/DEPLOY.md](docs/DEPLOY.md) |
| The website's API | [docs/FRONTEND.md](docs/FRONTEND.md) |
| The website's code | [frontend/README.md](frontend/README.md) |

**Built with** FastAPI and Python 3.13, React and TypeScript, Supabase (Postgres), Cerebras, and Vercel.

## What an officer sees

Every case shows where the money went, and can replay the theft. These pictures use demo data.

![Where the money went, from bank to bank](docs/images/money-map.png)

Every decision has a receipt: the points, the bank's rule, the evidence, and what we rejected.

<img src="docs/images/receipt.png" width="560" alt="The receipt of a freeze, with its points, rule and evidence">

## How it works

```mermaid
flowchart LR
    City([Byte City]) -- events --> Intake[Event API<br/>saves, answers 200]
    Intake --> DB[(Postgres)]
    DB --> Engine[Engine<br/>always on, one at a time]
    Engine -- look up, freeze, close --> City
    Engine -- text and scans --> LLM[LLM<br/>reads and writes only]
    DB --> Portal[Admin panel<br/>and bank portal]
```

For each message:

```mermaid
flowchart TD
    M[Message] --> R[LLM reads it:<br/>intent, story, amount, ids]
    R --> Q{What is it?}
    Q -- question, spam, quarrel over goods --> A[Answer, no case]
    Q -- wants money released --> L[Check the caller,<br/>then the records]
    Q -- theft --> P[Find the payment<br/>in the bank records]
    P --> T[Trace the money,<br/>account by account]
    T --> S[Score each account:<br/>evidence against AND for it]
    S -- involved --> F[Pick the bank's rule,<br/>collect its proof, freeze]
    S -- unsure --> W[Watch and ask]
    S -- innocent --> I[Leave it alone]
    W --> T
    F --> C[Confirm, renew or undo]
    C --> X[Close: reply and report]
    L --> X
```

`advance(case)` looks at what is known now and does whatever should happen next. It never depends on where it stopped, which is why a crash in the middle of a run is harmless.

## Choices, and what we rejected

| We chose | Instead of | Because |
|---|---|---|
| The LLM reads and writes. Code scores, decides and acts | An LLM agent that calls the bank API | The same facts must give the same decision, and we must be able to defend it. An order hidden in a message, a file or a payment note can't move money, because the model has no way to act. How it reads the caller's story does add points, so we check every id and amount against the bank's records |
| Points for and against an account, each with a reason | One LLM verdict, or a trained model | An officer can follow every point and disagree with one. There is no data to train on |
| Two limits: 38 for an account that the owner reported, 45 for accounts further on | One limit | City Notice 2 asks for only a light check before freezing reported money. An account that nobody reported deserves more proof |
| Bank rules as data, prepared and checked before a run | Searching the documents during a run | The library never changes, so a search would only add time, cost and mistakes. A rule change in a run is read once, and replaces the data for that run only |
| Save an action, then send it. If there is no answer, look in the bank's records | Send it again and trust the `Idempotency-Key` | The API says *if* the bank recognises the key. A second request could freeze twice, and Byte City Bank refuses it |
| A function that only saves events, and a separate engine | One server for everything | If the engine stops, no event is lost. It carries on from the database |
| A lease, so that one engine works at a time | Hoping that only one runs | During a deployment, the old and the new engine overlap |
| Templates for case results, the LLM for questions | The LLM for every reply | Amounts are always right, nothing private can slip in, and it costs nothing |

## Things we learned from the city

- `FC-02`, an "Emergency Directive", has no force: `CN-01` lists who may make rules, and its issuer isn't on the list.
- Neon's circular promises 30 minutes for a temporary freeze, but the bank ended ours after 20. We believe the API, so we renew early.
- A bank can take our request and never answer. We found one still "pending" in its records, and did not send it again.
- A thief may ask for "his" money back with a good story. Owning the account isn't enough: the records have to agree.

## Care with people's money and data

- **Two victims, one suspect:** when money from several cases meets in one account, each Taka that leaves counts for one victim only.
- **We ask, and don't guess:** payments that only add up to the reported amount are never frozen unless the caller spoke of several, and only one group of payments fits.
- **Never more than was stolen:** the freezes of a case together can't pass the stolen amount.
- **Looking for innocence:** earlier dealings, a steady shop or a real agent count against a freeze. An honest shop keeps its money even if the buyer's was stolen (`CN-03`).
- **A second look:** every new fact triggers a new judgement, and a freeze that turns out to be wrong is lifted.
- **What another bank sees** of a shared case: the path, the amounts, our verdict and the evidence ids. It needs those to act. It doesn't see full account numbers, the customer's words or how an account behaved, because they concern another bank's customer. The server enforces this (`backend/app/portal/views.py`).
- **Officer corrections** change later decisions, but only within limits. One can never freeze an account by itself.

## Optional tasks, and how to check them

| Task | How to check |
|---|---|
| Linked cases | Open a case whose money reached an account that another case also names. "Linked cases" shows both |
| Money map | Open a theft case in the bank portal and move the time slider |
| Officer corrections | As a bank officer, mark an account in a case as wrong and say why. In the next similar case, its receipt shows "An officer corrected us", with the points |
| Private logs | Search the engine's logs for the phone number of any victim. `backend/app/privacy.py` removes them |

## Limits we know

- The points are our judgement, tested on the Test Runner's problems. Real use would need real outcomes to tune them.
- We count stolen money as leaving an account first. That never misses a path, but it can follow a harmless payment, which is why every account is judged separately.
- At a bank that isn't connected we can't see the owner, the balance or older payments, so we are less sure there, and say so.
- **A caller who lies well about a first payment to a stranger can still cause a wrong freeze.** We know how to close this gap, and chose not to: in our practice runs, 8 of 21 freezes (some problems were run twice) rested only on the caller's word, and we judged all of those thefts to be real. Waiting for more proof would have let that money go, and City Notice 2 allows a light check. The receipt says so each time, the officer can correct us, and the release path exists for the honest receiver.
- We follow at most 14 accounts and 5 steps, the largest amounts first. If money goes further, the case says how much we didn't follow.
- We hide phone numbers in the text we send to the AI, but we can't hide them inside a scanned picture.

## Results

On 1 January 2027, on the organizers' practice problems. "Wrong" is our own reading of the bank records.

| | Online, the first version | The hardest problem, after our last fixes |
|---|---|---|
| Problems | `test-3`, `test-4`, `test-5` | `test-8`, on our own computer |
| Cases | 7, all closed | 8, all closed |
| Stolen money frozen | 305,000 of 325,000 Tk | 335,000 of 355,000 Tk |
| The rest | 20,000 Tk was cash before the victim wrote | The same 20,000 Tk |
| Wrong freezes | 0 of 6 | 0 of 7 |
| AI calls | 17, none failed, about $0.03 | 25, none failed, about $0.05 |

Online, we also stopped the engine in the middle of a case. It was away for 68 seconds, caught up in 5, and repeated nothing.

**If a number differs from the Test Runner's dashboard:** it doesn't list a freeze when the bank never answered our request. `GET /freezes/{id}` shows that the freeze is active.

## Code

```
backend/app/
  main.py, intake.py     the web app and the event API
  engine.py, lease.py    the worker for each run, and its lock
  cases/                 the workflows: desk, theft, release, actions, records
  fraud/                 tracing, assessment, corrections
  policy/                the banks' rules, and reading a new one
  ai/                    the LLM, the reader, the document library
  portal/                sign-in, and what each bank may see
  storage/               tables
backend/tests/           whole runs against a fake city, with failures
frontend/                the admin panel and the bank portal
scripts/                 start, deploy, and connect to a city
data/documents/          the banks' documents, as the city gave them
```

Tests: `cd backend && uv run --no-project python -m pytest -q`

## Contributors

| | Name | Worked on |
|---|---|---|
| [<img src="https://github.com/mijan-x.png?size=80" width="40" alt="">](https://github.com/mijan-x) | **Md. Mijanur Rahman** · [@mijan-x](https://github.com/mijan-x) | Team leader, backend and deployment |
| [<img src="https://github.com/Maverick-145.png?size=80" width="40" alt="">](https://github.com/Maverick-145) | **Antu Dev Nath** · [@Maverick-145](https://github.com/Maverick-145) | Front end |
| [<img src="https://github.com/HasanAl-17.png?size=80" width="40" alt="">](https://github.com/HasanAl-17) | **Md. Hasan Ahmed** · [@HasanAl-17](https://github.com/HasanAl-17) | Team member |
| [<img src="https://github.com/charcha23.png?size=80" width="40" alt="">](https://github.com/charcha23) | **Charcha Talukder** · [@charcha23](https://github.com/charcha23) | Team member |
