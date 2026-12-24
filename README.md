# A/B testing platform

A web app that plans A/B tests, runs them on a demo shop, and says when there is enough evidence to decide. It also re-analyses **32,487 real tests** with 538 million visitor assignments.

**[Open the live app](https://ab-testing-platform-nrpv.onrender.com)** (free hosting: if nobody has used it recently, the first page takes about a minute)

**React + TypeScript · FastAPI · Flask · PostgreSQL · Python (NumPy, SciPy, pandas)**

![What the real tests show](docs/images/luck_and_split.png)

**On this page:** [The idea](#the-idea-in-plain-words) · [Findings](#what-i-found-in-the-real-tests) · [App](#the-app-page-by-page) · [Run it](#run-it) · [How it fits together](#how-it-fits-together) · [Limits](#limits)

## The idea in plain words
An A/B test shows version A of a page to some visitors and version B to others, chosen at random, and compares what they do. Because the split is random, a real difference must come from the change itself.

The hard part is luck. If 50 of 1,000 visitors buy on page A and 65 of 1,000 on page B, B looks 30% better. But two identical pages would show a gap that big about 15% of the time. **This app decides when a difference is too large to be luck, and warns when a test cannot be trusted.**

## What I found in the real tests
The data is the Upworthy Research Archive: every headline and image test a US news site ran from January 2013 to April 2015.

1. **Six months of tests had a fault.** Visitors should be split evenly between versions. From July to December 2013 most tests fail that check. The archive's authors reported the same fault in 2024; this check finds the period from the data alone (70% of tests inside it fail, 0.5% outside). I left those tests out.
2. **35% of the valid tests found a clear difference** (8,985 of 25,352), after allowing for the number of tests.
3. **Half of a winner's lead is luck.** The best version beat its test's average by 34% on the visitors used to pick it, and by 17% on other visitors.
4. **Headlines with a number got 6.9% more clicks; questions got 9.0% fewer.** I formed the ideas on 15% of the tests and checked them on the other 85%. Five of the eight ideas held.
5. **The tests were small.** A typical one could only find a lift of 74% or more reliably.

## What the app does
- **Plans** a test: how many visitors are needed to find the difference you care about.
- **Runs** it on a Flask demo shop that shows each visitor version A or B and reports what they do.
- **Decides:** launch B, keep A, no clear difference, or broken split. It may be checked at any time without raising the risk of a false winner.
- **Proves itself:** simulated visitors follow a hidden answer, which the app reveals at the end.

## The app, page by page
### 1. Real tests: what 32,487 experiments teach
The picture at the top shows two findings. On the left, the version that wins looks 34% better than average, but only 17% better on visitors who were not used to pick it. On the right, the blue months are those in which visitors were not split fairly.

![Headline findings](docs/images/headlines.png)

On the left, each dot is the change in clicks when a headline has that feature, compared with other headlines in the same test. The line through it is the range of plausible values. Filled dots held up on tests they were not found on. Below these charts you can search all the tests. [See the whole page](docs/images/real_tests.png).

### 2. My tests: plan, run and decide
![A finished test](docs/images/verdict.png)

You need an account for this page. The orange line is the difference between B and A as visitors arrive, and the shaded area is the plausible range. The range is wide at first and narrows. **The test ends when the whole range is above or below zero.** Here that took about half the planned visitors. An ordinary test would have called a winner after only 234 visitors, long before the evidence was solid.

The visitors come from this demo shop, which shows each person version A or B:

![Version B of the demo shop](docs/images/shop.png)

### 3. Can you trust it?
![Can you trust it?](docs/images/method.png)

20,000 simulated tests of each kind, with the right answer known in advance.

### Why the rule matters
In 20,000 simulated tests where A and B were equal, checking an ordinary test 100 times declared a false winner **38%** of the time. This app's rule did so **4.1%** of the time, and still found 84% of real winners.

## Run it
You need Python 3.12 or later and Node.js 22.12 or later. PostgreSQL comes with the Python packages, so there is nothing else to install.

```
git clone https://github.com/mangesh0508/ab-testing-platform.git
cd ab-testing-platform
python start.py
```

The first run takes a few minutes and downloads about 95 MB. It then opens http://localhost:8001; the shop runs on port 8002. To use your own PostgreSQL server, set `DATABASE_URL` first.

Tests: `.venv/Scripts/python -m pytest` and `npm --prefix web test` (on Mac or Linux, `.venv/bin/python`).

## How it fits together
```
React app  <->  FastAPI  <->  PostgreSQL
                  ^  |
     events, tests|  |"send simulated visitors"
                  |  v
               Flask shop  <-  visitors (real or simulated)
```

| Folder | What is in it |
|---|---|
| `src/stats.py` | every formula, in about 100 lines |
| `src/archive.py`, `src/prove.py` | the analysis of the real tests; the simulations |
| `src/api.py`, `src/experiments.py` | the API; storing events and reaching a verdict |
| `src/shop.py` | the demo shop and its simulated visitors |
| `src/web.py`, `render.yaml` | the online version: app and shop in one service |
| `sql/schema.sql`, `web/` | the database; the React app |
| `docs/` | [the data](docs/01_data.md), [the statistics](docs/02_statistics.md), [the app](docs/03_app.md), [hosting](docs/04_hosting.md) |

## What is real and what is not
- **Real:** the Upworthy tests, their visitors and clicks.
- **Simulated:** all visitors to the demo shop. They prove that the method works, and say nothing about real shoppers.

## Limits
- The archive holds totals per version, not single visitors, so it cannot show how different people reacted.
- The headline results come from one news site in 2013 to 2015, and editors chose what to write. They may not carry over.
- The app compares two versions on one yes-or-no measure. It does not handle average order value or several versions at once.
- It has not been tested under heavy traffic. The [online version](docs/04_hosting.md) is a demo on a small free server, with limits to match.

## Credit
Matias, J. N., Munger, K., Le Quere, M. A., and Ebersole, C. (2021). *The Upworthy Research Archive, a time series of 32,487 experiments in U.S. media.* Scientific Data 8, 195. https://doi.org/10.1038/s41597-021-00934-7. Data licence: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The analysis here is my own; the authors have not reviewed it.
