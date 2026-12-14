# Topic retrieval and evidence replay

## Evaluation on December 14, 2026

The read-only sample included 798 saved article analyses and 4,450 active topics.
For each article, rank the existing candidate IDs alongside the topic-only index
using the same source snapshot. Preserve the former candidates and add at most 20
from the independent ranking. Of the sample, 379 applied analyses had a selected
primary topic available for comparison. The table counts articles with at least
one of those primary IDs in the first K candidates.

| K | Previous candidate order | With topic retrieval |
| ---: | ---: | ---: |
| 1 | 68 | 144 |
| 5 | 123 | 223 |
| 10 | 183 | 247 |
| 20 | 240 | 264 |
| 40 | 316 | 329 |
| 80 | 379 | 374 |
| 100 | 379 | 379 |

The previous labels came from the earlier workflow. They favor that candidate
set and cannot establish classification accuracy. The larger shortlist averaged
89.6 topics, up from 77.4. The five results beyond position 80 matter when
considering any future truncation. The byte limit still applies. Among 118
unmatched cases, 86 gained a new candidate in the top 20. A new candidate alone
does not resolve a missing subject.

Nine source snapshots matched prior live Luna topic calls. Replaying the revised
shortlist with copied quotes required eleven calls including retries and 174,006
total tokens. Using request-local topic and passage IDs gave nine first-pass
validation successes in nine Luna calls and used 140,892 tokens. Eight returned
a primary classification and one abstained. The original nine Luna calls used
171,663 tokens. This is a small transport and validation test. Token counts include
cached input and cannot be read as a bill or a quality guarantee.

An independent catalog replay joined profile references, dedicated sites and
53,860 pairs with shared coverage in at least two published articles. It selected
61,435 of 9,899,025 possible pairs using the current profiles of 4,450 active
topics. No new subject proposals existed in that snapshot. This measures candidate selection only. Research calls also depend on
batch size, prompt length, exclusions, repeated full responses and later edits.
A failed quote check on an older edge is a review signal. Preserve those records
until their original sources and identities have been reviewed.

## Rechecking unmatched articles

In a separate replay, sort the 77 unmatched cases outside the first sample
without a CVE or GHSA identifier in the headline by the SHA-256 hash of the
article ID. Take the first 12. Four returned an explicit primary match and
nine suggested at least one missing subject. The groups overlap. Two outputs
that claimed readiness had only supporting matches alongside missing subjects.
The worker now keeps the suggested identity for review and preserves the
supporting role without using it as a primary match. The eight explicit primary
matches and single abstention in the first sample were unchanged. These are
specialist outputs, before editorial checks, publication or topic approval.

## Topic and relationship checks

A read-only comparison found 1,194 cached profiles that differed from the
catalog, including 959 unfinished scans. Across 16 sampled topics, 80 successful
research jobs in a day covered only 16 distinct topic and cursor combinations.
A stale profile blocked progress even after successful research. Migration
0043 refreshes the scheduler profiles and preserves historical job evidence.
Future drift starts a fresh scan before any more research runs.

An isolated Codex 0.177.4 check used Luna for drafts and Sol for independent
verification with public project sources. The two stages now use the same topic
kind definitions. pgAdmin and ripgrep passed as tools and Astro as a framework.
The relationship checks confirmed FastAPI's use of Python and dependencies on
Pydantic and Starlette, plus Next.js's dependency on React and its conditional
TypeScript compatibility. The unrelated Chai candidate was omitted. These checks
used real model calls without writing proposals or links to production. The
sample is too small to estimate precision or recall across the catalog.

## Rollout checks

Compare matched windows for new articles, pending work by blocker, successful
publication, validation retries, capacity deferrals and spend per completed
article. Sample the actual selected subjects, refusals and new proposals. Check
that an approved topic has current primary-source proof and that affected
articles are reconsidered. Separately track semantic verdicts, verified links
per research call, pending reviews and the number of scopes preserved. Use the
same account allowances in each window. Never count a queued job, candidate or
automatic rejection as an article published or a link established.
