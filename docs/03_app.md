# 3. The app

## Three parts, three jobs
- **Flask shop** (`src/shop.py`): ordinary web pages for shoppers. It picks the version, shows it, and reports views, baskets and purchases. If the API is away, everybody simply sees version A and can still buy.
- **FastAPI** (`src/api.py`): the only part that touches the database. It checks every request, stores events, reaches verdicts and serves the web app.
- **React** (`web/`): the screens for the person running tests.

**Why two Python frameworks?** They do different jobs. Flask is made for simple server-rendered pages. FastAPI is made for data interfaces: it checks types and documents itself at `/docs`. In real companies the shop and the testing platform are also separate systems, often run by separate teams.

## What happens when a visitor arrives
1. The shop reads the visitor's cookie, or sets one.
2. A hash of test and visitor gives A or B: always the same for the same person.
3. The page is sent with `Cache-Control: no-store`, so no cache can hand one person's version to another. That is thought to be the fault behind the broken Upworthy tests.
4. The event goes to the API in the background, so the shopper never waits.
5. The API locks the test, stores the event and decides whether the evidence is enough. The lock makes batches take turns, so two arriving together cannot both miss the verdict.
6. After a verdict, the test takes no more visitors.

One person counts once, however often they return: the database key is (test, visitor).

![Version B of the demo shop](images/shop.png)

## Simulated visitors
"Send simulated visitors" asks the shop to run visitors through the same pages a browser uses. Each follows a hidden answer: no difference, B better, B worse, or B's page failing for one visitor in ten. The API does not send that answer to the browser until the test is over. The four examples were made this way, with seeds 1 to 4, and I kept the first result.

## Security
- Passwords are stored as Argon2 hashes, never as text.
- The login cookie cannot be read by scripts (`HttpOnly`) or sent by other sites (`SameSite=Strict`). The database keeps only its fingerprint, and logging out makes it worthless.
- Five wrong passwords block a name for 15 minutes. "Wrong name" and "wrong password" give the same answer in about the same time.
- People see only their own tests. Someone else's test looks as if it did not exist.
- Only the shop, with a key made on this computer, may report events.
- All SQL values are passed as parameters. Text in CSV downloads cannot run as an Excel formula.

**Before putting it on the internet** it would need HTTPS (then set `AB_HTTPS=1`), a PostgreSQL server with a password, limits on sign-ups and requests per address, and backups. The database bundled here trusts any program on this computer, which is fine only for local use.

## Choices worth explaining
- **SQL does the counting.** The evidence chart comes from one query with window functions (`HISTORY` in `src/experiments.py`), not from loading all visitors into Python.
- **Simulations run once** and are stored, so the pages open quickly.
- **No Docker.** It is not installed on the computer this was built on, so I could not test it and left it out.

## Tests
| File | What it checks |
|---|---|
| `tests/test_stats.py` | every formula against a second source |
| `tests/test_archive.py` | stored results against the paper, SQL and SciPy |
| `tests/test_app.py` | accounts, privacy, events, verdicts and the shop, in a temporary database |
| `tests/test_start.py` | the starter |
| `web/src/app.test.ts` | wording, rounding and downloads |
