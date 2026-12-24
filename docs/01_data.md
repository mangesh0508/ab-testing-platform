# 1. The data

## Where it comes from
Upworthy tested different "packages" (a headline, an image and a short summary) for the same story and kept the one that got the most clicks. The results are public under CC BY 4.0, on the [Open Science Framework](https://osf.io/jd64p/).

`src/download.py` fetches three files and records their size and fingerprint in `data/manifest.csv`. The archive's authors split the tests at random:

| Part | Tests | Used here for |
|---|---|---|
| Exploratory | 4,873 | forming ideas about headlines |
| Confirmatory | 22,743 | checking them |
| Holdout | 4,871 | checking them |

## Does it match the published paper?
Yes, exactly: 32,487 tests, 150,817 versions, 538,272,878 visitor assignments. `src/archive.py` stops if these differ. No test appears in two parts, and no version has more clicks than visitors.

## Problems found, and what I did
| Problem | How many | Decision |
|---|---|---|
| **Visitors split unfairly** from 25 June 2013 to 10 January 2014 | 7,014 tests in the period; 70% fail the check | Left out of all findings, as the authors advise. Still searchable in the app |
| Split unfairly outside that period | 119 tests (0.5%) | Left out |
| Only one version | 2 tests | Nothing to compare: left out |
| `significance` column | all rows | Ignored: the authors say it has no clear meaning. I calculate my own |
| `winner` column | 7,664 versions | It means "chosen by the editors", not "won the test". Shown as such |
| Missing headline or image | 1 and 181 rows | Kept: the visitors and clicks are valid |

## Reading the unfair split
If 12,000 visitors are dealt at random between four versions, each gets close to 3,000. In a faulty test the numbers are much further apart than chance allows. Then the groups may hold different kinds of visitors, so a difference in clicks may come from the people and not from the headline. The authors think a caching fault caused it: some visitors were handed a page saved for somebody else.

**The check:** a chi-square test on the visitor counts, with a strict limit of p < 0.001. With 32,000 tests, the usual 0.05 would raise about 1,600 false alarms.

## Tables
`sql/schema.sql` has two schemas. `archive` holds the real tests (`tests`, `versions`, `findings`) and can be rebuilt at any time. `app` holds accounts, experiments and visitors. The database itself refuses impossible rows, such as more clicks than visitors, or a finished test without a verdict.
