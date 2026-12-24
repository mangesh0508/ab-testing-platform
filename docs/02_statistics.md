# 2. The statistics

## The idea in one example
A shop shows a blue button (A) to 1,000 visitors and a green one (B) to another 1,000.

| | Visitors | Bought | Rate |
|---|---|---|---|
| A: blue | 1,000 | 50 | 5.0% |
| B: green | 1,000 | 65 | 6.5% |

B looks better. But if the colour made no difference, luck alone would produce a gap this big in about **15%** of such tests. With 10,000 visitors each and the same rates, luck would almost never do it. An A/B test is a way to tell the two situations apart.

Visitors are assigned **at random**, so the groups are alike in everything else. That is why a fair test shows that the change *caused* the difference.

## Planning: how many visitors?
Before the test you state today's rate and the smallest difference worth finding. For a rise from 10% to 12%:

    visitors per version = (2.2414 + 0.8416)² × (0.10 × 0.90 + 0.12 × 0.88) / 0.02² = 4,648

- **0.8416** gives an 80% chance of finding a difference that is really there (the *power*).
- **2.2414** limits false winners to 5%, however often you look.
- Halving the difference needs about **four times** as many visitors.

## Why not simply check for p < 0.05 every day?
Every look is another chance for luck to cross the line. In 20,000 simulated tests with no real difference:

| Looks | 1 | 2 | 5 | 10 | 20 | 50 | 100 |
|---|---|---|---|---|---|---|---|
| False winners, ordinary test | 5% | 8% | 14% | 20% | 25% | 32% | 38% |

This app: **4.1%** with 100 looks.

**How it works.** With no real difference, the running result wanders like a random walk. For such a walk, the chance of *ever* going beyond a line at ±c before the planned end is at most 4 × P(Z > c) (the reflection principle). Setting that to 5% gives c = 2.2414. Early on, the range is wider by 1 / √(share of planned visitors), so an early win must be very large to count.

**The price:** up to 21% more visitors than a test with one look at the end (4,648 against 3,839 per version). But clear winners end early: with a real difference, tests used 71% of the plan on average.

This is a simple member of a family called *group sequential tests*; the line has the same shape as the well-known O'Brien-Fleming rule.

## The four verdicts
In this order, after every batch of visitors:
1. **Broken split** if the visitor counts favour "not 50:50" by more than 1,000 to 1.
2. **Launch B** if the whole plausible range is above zero.
3. **Keep A** if the whole range is below zero.
4. **No clear difference** once all planned visitors have come.

Otherwise: keep collecting. The split comes first because no result can be trusted without a fair split, however good B looks.

## The real tests: four questions
**How often is there a real difference?** I use one chi-square test per experiment. With 25,352 tests, about 1,268 would look significant by luck alone, so I use the Benjamini-Hochberg method: among the 8,985 clear results, at most about 5% are expected to be luck.

**Is a winner as good as it looks?** I deal each version's visitors into two random halves, pick the winner on one half and measure it on the other. Its lead shrinks from 34% to 17% above the test's average. This is called the *winner's curse*: the version in first place is usually good **and** lucky.

**What makes a headline work?** I compare versions of the same test with the same image, so the story, the day and the picture cannot explain the difference. Results are combined with the Mantel-Haenszel method, treating whole tests as the unit. Eight ideas were formed on the exploratory part. An idea *holds* only if it was significant there **and** on the other 85% of tests, in the same direction, after a Holm correction for eight ideas.

| Feature | First look | Checked | 95% interval | Holds |
|---|---|---|---|---|
| Contains a number | +6.5% | +6.9% | +5.5% to +8.3% | yes |
| Longer than 80 characters | +4.7% | +3.9% | +3.0% to +4.8% | yes |
| Starts with "This" or "These" | +4.8% | +3.5% | +1.8% to +5.3% | yes |
| Two or more sentences | −0.1% | +0.8% | −0.1% to +1.7% | no |
| Says "you" or "your" | +0.3% | +0.4% | −0.7% to +1.4% | no |
| Quotes someone | −0.8% | −3.9% | −5.5% to −2.2% | no |
| Uses a word in capitals | −5.0% | −4.3% | −6.1% to −2.4% | yes |
| Asks a question | −9.9% | −9.0% | −10.0% to −7.9% | yes |

"Quotes someone" looks strong on the checking tests, but I had no reason to expect it from the first look. My own rule says it does not count, so it does not.

**Does the method hold on real people?** In 194 groups, Upworthy ran versions that were identical in everything the archive recorded. A 5% test should be fooled in about 10 of them, and it was fooled in exactly 10.

**A caution.** In 1,702 more groups, only the text for sharing differed, and 23% of those differ in clicks. So either visitors saw that text, or the archive leaves something out. Large patterns over thousands of tests are safer than any single old test.

## How the formulas were checked
Each one is compared in `tests/test_stats.py` with a second source: SciPy, a hand calculation, a numerical integral, or a simulation. The archive's stored results are compared with plain SQL. The simulation is checked to give the same verdicts as the app's own function.

## Questions an interviewer may ask
**What does p = 0.03 mean?** If the versions were really equal, a difference at least this big would appear 3% of the time. It is *not* a 3% chance that the versions are equal.

**The test shows no clear difference. Are A and B equal?** Not necessarily. The difference may be smaller than the test could find. Look at the plausible range.

**B is ahead after one day. Can we stop?** Only if the rule was built for early looks. Even then, expect the true win to be smaller: tests that ended in the first half showed 3.7 points when the truth was 2.0.

**What is a sample ratio mismatch?** The groups are clearly not the size you planned. It usually means a fault: a slow page, a redirect, a cache, a bot filter. Find it and run the test again; do not correct the numbers afterwards.

**Why a hash instead of a random number per visit?** The same person must always see the same version. A hash of test and visitor gives that without storing anything, and it is unrelated between tests.

**Why not a Bayesian method?** It would also work. I chose this one because its promise, a false winner in at most 5% of tests, can be checked by simulation, and I did.
