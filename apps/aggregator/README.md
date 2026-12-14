# Aggregator

## Source processing and rollout

Source profile lookup and source relevance assessment are independent operations in
the existing source-enrichment outbox. Profile work uses guarded feed/website fetches;
assessment uses its saved bounded sample on the source-analysis queue. Retrying a
failed assessment keeps the completed profile. Already-queued assessments obey the
AI kill switch before claiming an attempt. Profile, relevance and logo completion,
plus the pending-review scheduler, reconcile the same admission checks, so completion
order cannot admit a source with unfinished required work.

For migration `0032_source_processing`, quiesce source dispatch and drain old coupled
source workers before migrating and deploying the new workers/API. Resume dispatch
only after all source and image workers understand split operations and admission
reconciliation. Legacy queued jobs are converted to profile-only when the new worker
claims them; existing source decisions and normal approved-source polling remain.
Do not run old coupled workers alongside split-operation deliveries: they can repeat
AI calls and bypass the new completion boundary. Before rollback, drain all queued or
running profile/relevance jobs and resolve explicit paused processing requests; the
migration refuses downgrade while either remains. Deploy old workers only after that
downgrade. The migration follows schema `0031` and must complete before the upgraded API
and workers start.

Explicit Profile, Assessment or Branding retries pause new ingestion on an approved
source until an operator selects Resume after processing settles. Existing articles,
approval and fetch history are retained. A fetch that was already running discards
its results if the source was paused before commit. An ingestion retry only recovers
the feed request and does not pause the source. Ordinary metadata refreshes do not
pause approved polling, and reads never backfill or revoke existing sources.

## Article decisions and recovery

Full automation rejects a pending article when its latest successful, current analysis
explicitly identifies unrelated content or a non-article page. An incomplete analysis can
support that rejection without applying missing publication fields. Content, editorial
revision, source approval and catalog checks still protect the decision. Publication
continues to require a complete applied analysis. Negative classifications do not generate
additional topic research. Explicit publisher paywalls are rejected
in every automation mode, independently of the AI content date window.

Extraction retains up to 60,000 characters, including code, separately from the smaller
language-detection sample. Thin publisher redirect pages require a matching visible link;
each target uses the guarded article fetcher, with a two-hop limit. A page description never
replaces a longer publisher feed summary as analysis evidence.

Article analysis `article-analysis-v9-specialist-steps` runs separate typed tasks for
developer relevance, page eligibility, source language, content type, content format,
topics, tags, title, overview and search description. Each prompt has one job, its
own version and required context. Matching tasks receive their respective catalog;
description generation uses the accepted overview. Identifying source titles skip
title inference. Eligibility checks stop unnecessary work on negative content.

The parent job persists each task's validated result and bounded retry state. A later
failure reuses completed work instead of sending the whole article through every task
again. The worker renews its lease before each call and permits a bounded 1,500-second
RQ run; calls hold no database transaction. Article fields apply together only after
the complete aggregate validates. Admin shows each task and its current retry/error.

The overview task requests concrete source-supported findings, mechanisms, comparisons
and limitations. Its length stays proportionate to the source within 1,200 characters,
without filler or invented facts. Sparse evidence remains insufficient rather than a
reason to expand a teaser. Contract/transport tests use deterministic responses;
semantic output quality still requires reviewing generated samples.

After a deployment, pending unpublished candidates with an older prompt version can
receive a current analysis through the normal scheduler. The prompt change does not
regenerate already-published overviews or itself request a production reanalysis.

The scheduler performs one recovery with the corrected extractor for old description-only,
empty, or 2,500-character extractions whose articles remain incomplete. Enrichment jobs carry
an extraction version from creation, so even terminal failures cannot repeat this recovery.
Legacy title-validation failures similarly receive one run under the corrected validator;
the request records its validation version and reason. Ordinary unchanged insufficient
evidence does not trigger additional analysis.

The administration overview distinguishes paywalls, negative classifications, incomplete
extraction, unresolved evidence, source eligibility and content date exclusions. Topic gaps
require catalog evidence; another analysis with the same catalog does not resolve them.
Missing content and uncertain classifications remain reviewable. Roll out the article workers
before the scheduler so recovery runs use the corrected extractor and validator. Update the
admin API and admin interface with that release for the corresponding blocker descriptions.

## Discovering subjects in articles

Migration `0043` adds `topic_mentions`, `article_subject` proposals, relationship
scope and a scan selection version. It refreshes stale scheduler profiles without
changing job history, cursors or in-flight ownership. Later bulk edits that
bypass normal change events trigger a new scan before more research runs.
Upgrade the database and all processes before enabling these settings. Each
switch defaults to `false`.

- `DEVFEED_TOPIC_RETRIEVAL_ENABLED` builds a separate topic index per catalog
  revision. It ranks exact names, aliases, project domains and repositories
  alongside BM25 description matches. A directly linked topic needs its own
  textual evidence. Only unqualified typed links contribute. A request can add
  up to 20 candidates to the existing topic list, subject to its own byte limit.
  Tag retrieval retains its existing limit. The model returns local IDs for
  candidates and publisher passages. The worker saves canonical IDs and quotes.
- `DEVFEED_TOPIC_SUBJECT_DISCOVERY_ENABLED` lets the topic specialist suggest
  up to three missing named subjects, including when a broader topic already
  fits. When a named subject is missing, a supporting topic retains its role.
  Publication requires an explicit primary match in that case. In full mode,
  each suggestion must match a publisher passage. A name in
  the title or current mentions from two publisher hosts can open a proposal.
  The identity check includes aliases and inactive topics. Previous proposals
  suppress duplicate attempts. `DEVFEED_ARTICLE_TOPIC_PROPOSALS_ENABLED`
  separately controls legacy proposals. No tag is required or created here.
- `DEVFEED_RELATIONSHIP_EVIDENCE_RANKING_ENABLED` selects peers to research
  from named references in topic descriptions, shared project sites, or two
  published articles with substantive coverage and at least one primary role.
  A newly approved subject can also use the primary topic of a published
  discovery article. These signals never establish a relationship. Each scan
  restarts once under this selection version. Manual pair research stays available.

Use bounded topic decisions for discovery. Article excerpts help disambiguate
namesakes. Independent verification checks the exact identity, developer
relevance and proposed fields against fetched primary sources. Aliases need
their own verbatim evidence. A candidate official website must match a fetched
page. For an existing minimally described primary topic, a matching project
domain can open a website-only review. That review preserves the draft, disallows
a redirect to a different site and never guesses a replacement URL.

With retrieval enabled, half a scheduler batch is available for first checks.
Older unchanged insufficient results back off for six hours after the initial
wait. Eligible unmatched results from the previous topic specialist get a
discovery pass. A newly approved subject wakes pending articles that mentioned
it. A durable grouped scan also handles matching older articles. Admission and
publication still check source eligibility, content, editorial state and current
catalog candidates. Reusable steps must match their own input and prompt.

Disable the switches to pause discovery and resume the earlier scheduling policy.
Keep schema `0043` while any article-subject proposals, mentions, new relationship
types or scoped links exist. Downgrade refuses to discard those records. Preserve
the verified release for rollback of configuration changes.

### Relationship review and consumer behavior

A proposal carries its evidence URL, a source quote and optional `scope`. A platform,
version, build or plugin requirement belongs in that field. Automatic review checks
that a quote identifies both distinct endpoints or identifies one on the other
project's registered site. A separate decision verifies the precise relationship,
direction and qualification. A missing source or inconclusive check leaves a
review note. Only a current negative verdict with verified evidence can lead to
automatic rejection under the new policy.

The graph stores a single claim per pair and relation. `compatible_with`,
`alternative_to` and `related_to` are symmetric. The public
`GET /v1/topics/{slug}/relations` omits conditional links by default. Include
`include_scoped=true` and display the supplied qualification to show those links.
General recommendations and partner matching skip conditional links. Existing
links remain in place. New evidence checks apply to incoming proposals.

### Model selection

In tiered routing, `DEVFEED_AI_FAST_MODEL` handles article analysis and topic
drafts at low effort. `DEVFEED_AI_RESEARCH_MODEL` handles research at medium
effort. `DEVFEED_AI_VERIFICATION_MODEL` optionally routes independent checks
to a separate model. `DEVFEED_AI_ARTICLE_RETRY_MODEL` optionally handles the
first article quality retry. A further validation failure can use
`DEVFEED_AI_ESCALATION_MODEL` within the existing attempt limit. Transport
errors and provider capacity pauses do not authorize a higher tier. Omit both
overrides to retain the original routing. Confirm model availability with the
configured Codex account before changing these settings.

The [retrieval replay](../../benchmarks/topic-retrieval.md) records the local
baseline, economic assumptions and checks to repeat after rollout.

## Analysis payload retention

The scheduler maintains one durable sweep per article/topic analysis history. Ordinary
ticks read two checkpoint rows; only a due sweep reads job history. Each page first reads
up to `DEVFEED_JOB_PAYLOAD_SCAN_BATCH_SIZE` old successful unpruned identities (1,000 by
default), then checks review/provenance/verification protections for those identities.
It redacts at most `DEVFEED_JOB_PAYLOAD_PRUNE_BATCH_SIZE` payloads per history (100 by
default). Job rows, results, hashes and accounting remain; only duplicate input payloads,
article catalogs and specialist output bodies are removed.

The checkpoint advances through protected rows as well as removable rows. Full pages
continue after `DEVFEED_JOB_PAYLOAD_PAGE_INTERVAL_SECONDS` (30 seconds); an exhausted
sweep starts again after `DEVFEED_JOB_PAYLOAD_SWEEP_INTERVAL_SECONDS` (one hour).
`DEVFEED_JOB_PAYLOAD_RETENTION_DAYS` remains 30 days. The age cutoff is fixed for each
sweep so new completions cannot extend a pass indefinitely; increasing retention days
immediately tightens that cutoff on a resumed page. A row completed late behind
the cursor, a locked row, or a newly eligible reviewed row is reconsidered next sweep.
Revisit delay therefore includes the remaining full pass and its cooldown.

Each page locks its checkpoint and commits payload rewrites and progress together.
Concurrent schedulers skip an owned page; a crash or timeout rolls it back for retry.
The page uses a two-second statement timeout, 100-millisecond lock timeout and
five-second transaction timeout on PostgreSQL 17+. Review/provenance rows are locked
before checking protections, and history locks skip active work.
New foreign-key references from ingestion can still use the locked parent; writes
to its review/provenance fields remain serialized. Queued, running,
failed, leased and young jobs remain intact, as does each subject's latest retained
successful result, even if a newer attempt failed. Pending article/proposal reviews,
current article provenance, queued/running research verification and pending relation
proposals also retain their evidence.

At defaults the maximum redaction rate is 288,000 jobs per history per day before
scheduler delay and contention. A pass over permanently protected history examines
at most 1,000 identities per history every 30 seconds. Monitor committed checkpoint
progress and `job_payload_retention_page` counts, database latency/WAL and ingestion
freshness under the deployed workload. These are capacity limits, not a measured
production throughput guarantee. Increase budgets only after representative measurement;
changing intervals affects subsequent committed pages. Reducing retention days applies
on the next sweep; increasing them also protects inputs during the current sweep.
See [migration and rollback](../../migrations/README.md#analysis-payload-retention-0037).

## Personal feed preparation

The scheduler runs a lightweight recommendation dispatcher independently of its
main ingestion cycle. It checks durable due work every second, prioritizes first
feeds, and enqueues those first builds ahead of routine ingestion. Existing feeds
retain their recurring refresh cadence. Both dispatcher paths use the same row
locks and delivery IDs, so concurrent scheduling coalesces safely; failed dispatch
leaves durable work available for retry.

`recommendation_refresh_dispatched` reports due-to-dispatch `wait_ms`, and
`recommendation_refresh_started` reports `queue_wait_ms`. Completion reports
`duration_ms` and article count in `recommendation_refresh_completed`. These
separate scheduling and queue delays from computation; they are not a promised
user-facing ETA. End-to-end production latency still requires observing these
logs alongside browser requests after deployment.

### Optional adaptive source cadence

Adaptive polling is disabled by default. Configure the shared gate and bounds on
both scheduler and ingestion workers, restart them together, and explicitly opt in
sources through the admin UI or CLI. Apply migration 0025 first. See
[CLI polling controls](../cli/README.md#adaptive-source-polling) for policy tuning,
manual-fetch semantics, gate-off reconciliation bounds and a reproducible workload
comparison. Successful lease-owned ingestion commits source evidence and cadence
atomically; failures and upstream cooldowns retain their existing retry policy.

## Partner catalog processing

A separate one-second dispatcher refills partner import, qualification and evaluation work
without waiting for the main scheduler's ingestion cycle. Each physical queue has its own
`DEVFEED_SCHEDULER_BATCH_SIZE` publication budget (100 by default). Partner publication pauses
when a queue has two batches waiting and resumes as workers consume them; other publishers
can also add work to these shared queues. Worker concurrency controls actual execution.

The refill loop alternates first access between pipeline and evaluation publishers.
Within the pipeline, import and qualification stages also alternate first access to shared
capacity, including when workers free only one slot at a time. The pipeline turn is stored
in Redis for its physical destination so concurrent publishers share that ordering. Each
refill reserves a quarter of its slots for delivery recovery, with the rest for new work;
either path can use the other's empty share. Redis connections are reused within a batch.
Publication locks use the physical destination, so logical kinds sharing a queue also share
its capacity lock. Job row locks protect retries without holding the catalog lock during
Redis I/O. Failed
publication remains in the PostgreSQL outbox and unique delivery IDs prevent duplicate work.
The main scheduler retains bounded dispatch as a fallback and schedules source imports and
qualification renewal separately from the fast refill loop.

Publication uses independent Redis clients with one-second connect/read timeouts and no
automatic command retries. A one-second batch budget stops additional enqueues; each eligible
stage can still attempt its first delivery so slow transport cannot permanently prevent
progress. An enqueue can use multiple Redis commands; these limits are not a hard deadline
for the whole transaction. Unattempted durable jobs remain unmarked for the next refill.
Worker claims retry contention outside the catalog transaction, with a five-second retry
budget. A contended claim releases the global catalog lock before its retry wait. A failed claim remains
recoverable from the durable outbox.

`partner_pipeline_dispatched` and `partner_evaluations_dispatched` count fallback publication
in scheduler tick logs; `partner_pipeline_refilled` and `partner_evaluation_refilled` report
the independent dispatcher. These counts measure publication, not completed imports or a
promised processing time for a large catalog.

## Managed publisher logos

Publisher and topic logos share a guarded importer: bounded public-URL fetching,
sanitation and rasterization of SVG, a normalized 96px transparent master, and lossless
WebP canvases at 16/32/64/96px. Content hashes identify immutable objects; changing a
source's logo URL schedules a replacement. Readers retain the last completed managed
logo while a replacement fails or retries. Clearing the URL removes the logo. Sources
not yet imported retain their publisher URL and its third-party cache policy.

Apply migration 0023 and deploy all Images workers with source-logo support before
queuing these jobs. Enable the existing image-storage/imgproxy configuration, then run
`uv run devfeed images backfill --sources --limit 100` in bounded batches. Repeating the
backfill skips completed assets and URLs already attempted; retry terminal failures with
`images retry JOB_ID`, or request a source explicitly with `images source-logo SOURCE_ID`.
Use `images source-logo SOURCE_ID --refresh` when the artwork changes at the same URL;
content hashes give changed bytes a new identity while readers retain the previous asset.
Existing dispatch, leases, checkpointing, and retry limits apply. Do not roll workers back
while source-logo jobs remain queued/running; drain them first. Migration downgrade removes
source-logo jobs and metadata, while stored immutable objects remain harmless.

The shared reader supplies each rendered logo size (12px feed cards, 23px previews,
30px catalogs/source pages) so browsers choose by DPR without publisher preconnects.
Run `tests/benchmarks/source_logo_encoding.py` against saved publisher PNGs with local
imgproxy, then `node tests/benchmarks/source-logo-delivery.mjs` for matched input,
viewport/DPR, byte-transfer, and warm-cache reports. Optional input sidecar JSON records
`source_url` and the measured `cache_control`; absent TTLs use an uncached baseline. Set
`DEVFEED_LOGO_LIGHTHOUSE=1` for matching mobile/desktop Lighthouse JSON and HTML reports. Review-only inputs, reports, and
screenshots stay under ignored `reports/source-logos`.

## Thumbnail encoding and recompression

New article thumbnails use WebP quality 70 at 320/480/640/768/960px widths,
under `thumbnails/v2/<original-sha256>/<width>.webp`. The managed-image metadata
schema remains v1; `thumbnail_version` separately identifies the encoder. Legacy
assets/checkpoints without that field retain q78 and `thumbnails/v1/...` keys.
Both namespaces remain readable, with one-year immutable cache headers. Existing
objects are never overwritten or deleted, and source, byte, pixel, animation and
transport limits remain unchanged. Topic-logo encoding is unchanged.

The 480px and 768px variants fill common card-width/DPR gaps; the maximum stays
960px. Small originals are never enlarged, and duplicate capped widths are omitted.
Product thumbnails retain their existing three-width policy. Legacy v1 jobs retain
their original sizes and encoder. Existing v2 objects keep their immutable keys
and bytes; the additional sizes use new keys in the same encoding namespace.

After deploying **all Images workers**, upgrade stored v2 articles in bounded batches:

```bash
uv run devfeed images resize --limit 100
```

This command reuses stored originals and completed variants, queues at most 500
articles per invocation, and performs no publisher HTTP or storage I/O in the CLI.
Published/recent articles are processed first. Active and previously attempted
resize jobs are skipped; retry terminal failures explicitly with
`uv run devfeed images retry <job-id>`. The worker adds missing widths and publishes
the sorted variant list with `thumbnail_layout: cards-v1` only after all sizes
finish. Processing or failure leaves the published list intact. A changed source
URL prevents the old job from replacing the image. Do not run the resize command
against workers that predate this policy. No resize batch is scheduled automatically.

The reader sizing change also works with older three-width lists immediately;
the additional widths become available only as workers process new or upgraded
articles. Reader rollback can consume either list. Do not delete saved originals
or existing thumbnail objects as part of this upgrade.

Deploy the Images worker changes completely before scheduling an upgrade:

```bash
uv run devfeed images recompress --limit 100
```

This bounded command queues eligible v1 articles with saved originals, prioritizes
published/recent articles, skips active and previously attempted v2 jobs, and performs
no HTTP/storage work in the CLI. Workers resume from saved originals/checkpoints
and publish v2 metadata only after all widths are ready. Readers retain v1 during
processing or failure. Use `images retry <failed-job-id>` for an explicit retry;
completed widths remain checkpointed. Repeating the batch drains eligible work
without automatically retrying terminal failures. A changed source URL cannot be
replaced by an old recompression job. Do not roll back to workers that lack v2
support while v2 jobs remain queued or running. Reader rollback can still consume
both URL versions because the metadata schema is unchanged.

The article pipeline board can explicitly retry image discovery or storage even
when an article already has a usable image. These jobs carry an `article_refresh`
marker in their existing storage metadata. Workers preserve the current URL and
managed variants until a current discovery result or complete replacement asset
can apply; captured URL checks prevent late results replacing a newer image.
Failed refreshes remain publication blockers and use the existing finite retries
and checkpoints. Deploy the updated image workers before using the board's forced
image retries: older workers ignore this marker and can short-circuit the request
as `already_present`. This change adds no queue or database schema.

For a repeatable encoder comparison, mount representative local inputs read-only
into the pinned Compose imgproxy image with `IMGPROXY_LOCAL_FILESYSTEM_ROOT`,
allow `local:///` only in that isolated benchmark container, and run
`uv run python tests/benchmarks/thumbnail_encoding.py`. It compares q78/74/70/66
at identical widths using the actual imgproxy encoder, writing byte counts,
encoding wall time (including transport), decoded-image error and review outputs
under ignored `reports/thumbnail-encoding/`. Keep production source restrictions
and signed URLs unchanged. `node tests/benchmarks/thumbnail-delivery.mjs` compares
q78/v1 and q70/v2 with fresh Lighthouse mobile and desktop profiles; it expects
`photo`, `screenshot`, and `text` outputs from the encoder benchmark. These isolated
fixtures measure compression independently of responsive variant selection, not
production page performance. The photographic benchmark used
[an Unsplash landscape](https://images.unsplash.com/photo-1501785888041-af3ef285b470?w=1600&q=95);
the UI screenshot and text example were captured locally. Review artifacts are
not repository assets and must stay untracked.

## Cached sitemaps

The scheduler starts a dedicated sitemap refresher immediately and checks for
due work every minute, independently of ingestion cycles. Keep the scheduler
running alongside the public API. Crawler requests only read completed snapshots
from shared Redis/Valkey; they never scan PostgreSQL or wait for generation.

`DEVFEED_SITEMAP_REFRESH_SECONDS` defaults to 900 (15 minutes).
`DEVFEED_SITEMAP_RETENTION_SECONDS` defaults to 86400 (24 hours): a failed refresh
keeps the last completed inventory available until that retention expires. A shared
lease allows only one builder across scheduler replicas, and publication verifies
all parts before atomically replacing the manifest. Visibility changes appear on
the next successful refresh; article pages still enforce current public visibility.

After successful publication, the previous generation's parts remain readable for
five minutes. Unpublished parts expire after six minutes. This bounds storage
without retaining every generation for a full day. Active parts outlive the
manifest by one minute. Redis operations use a dedicated Sentinel-aware pool,
three-second operation timeout, and independent circuit breaker.

A completely cold cache, incompatible snapshot format, or sitemap-cache outage
returns a retryable 503 until background generation succeeds. During rollout,
verify `/sitemap.xml` and a listed part return 200 before declaring the sitemap
ready. No schema migration is required.

## Partner assessment diagnostics

Qualification validation failures retain fixed messages for malformed responses, missing
capability evidence, evidence URL or quotation mismatches, generic technology categories,
and technologies absent from the evidence. The durable job error and terminal product
assessment reason carry the safe message. Job payloads retain `diagnostic.code` and
`diagnostic.stage`; retry/failure logs include `diagnostic_code` and `assessment_stage`
alongside the existing job, product and attempt identifiers. Successful retries clear
the stored diagnostic.

Unknown failures retain a generic message and stage. Raw model responses, page text,
credentials and arbitrary exception messages are excluded from these diagnostics. Evidence
rules, qualification gates and retry timing/limits are unchanged. Existing failed jobs
are not rewritten or retried automatically.

## Priority queues and dedicated overrides

Ordinary jobs use three physical RQ queues by default. Each queue has its own
worker deployment, so sustained high-priority work cannot consume the capacity
reserved for default or low-priority work:

| Queue     | Default work                                                        | Worker replicas |
| --------- | ------------------------------------------------------------------- | --------------: |
| `high`    | Fresh article analysis, enrichment and interactive feed preparation |               4 |
| `default` | Routine ingestion, analysis, discovery and enrichment               |               4 |
| `low`     | Notifications                                                       |               1 |

These are separate consumers of one queue each, rather than a single deployment
that always polls high before default before low. Priority affects when a waiting
job starts; it does not interrupt work already running. Job kinds remain distinct
for provider admission, retries, leases and metrics even when they share a queue.
During an AI-provider pause, workers perform a bounded forward scan for runnable
non-AI deliveries without moving paused AI jobs. This permits a runnable delivery
to pass paused work rather than enforcing strict FIFO during the pause.
The scheduler, search indexer and analytics process remain separate. After its
one-time import, the analytics process repairs missed current-state observations
for both priority pools and dedicated overrides; it does not add another RQ pool.

Set `DEVFEED_DEFAULT_QUEUE_FAIRNESS_ENABLED=true` on the scheduler and default
workers to share a busy default queue. The default is off. Each worker cycles
through a feed fetch, a topic or relationship review (including verification),
another feed fetch and the oldest eligible delivery. An empty turn goes to the
oldest eligible work. Only a successful claim advances the cycle. A worker
checks at most the first 1,024 identifiers for up to four matching candidates
before falling back to the normal page. Quota, readiness and suspension checks
still apply. Workers continue the normal forward scan across paused work.

With this option the scheduler also aims for 16 waiting deliveries when adding
older article checks to the default queue. It allows at least one per tick for
outbox recovery. Excess work waits in PostgreSQL. Fresh work, dedicated queues
and provider budgets are unchanged. Rolling the setting back to false restores
the previous order without moving any jobs or migrating the database.

Worker Redis control calls have connect/read limits of at most five seconds and no command
retries. Intentional idle dequeue waits use a separate connection and wait at most ten
seconds; they cannot enlarge the control connection's timeout. Admission reads job hashes in
small batches, checks its scan time budget and confirms heartbeats between batches. Provider
readiness has a five-second RPC budget and can still delay selection. Work already
running occupies its RQ consumer until it completes or reaches its job timeout; use a
dedicated job queue override when a kind needs independent execution capacity.

Images and solver work keep separate physical queues and credentialed workers.
Image-storage credentials and solver endpoints are never mounted on general
priority consumers. Compose runs nine priority consumers plus one Images worker;
retain the existing isolated solver worker for eleven production worker pods.
The default counts are a starting resource budget, not a throughput guarantee.

```sh
docker compose --profile ai up -d
```

The `ai` profile starts the local Codex server; omit it when using an external
endpoint. All priority workers use the full backend image, containing discovery,
enrichment and AI dependencies and a read-only Codex socket. API authentication and image-storage credentials remain separate.

Set each deployment's capacity independently:

```dotenv
DEVFEED_HIGH_WORKER_REPLICAS=4
DEVFEED_DEFAULT_WORKER_REPLICAS=4
DEVFEED_LOW_WORKER_REPLICAS=1
```

`DEVFEED_JOB_QUEUE_OVERRIDES` maps logical job lanes to their physical destination.
For example, reserve a dedicated queue for both
fresh and routine article analysis:

```dotenv
DEVFEED_JOB_QUEUE_OVERRIDES={"article-analysis-fresh":"article-analysis","article-analysis":"article-analysis"}
```

Start consumers for the override, for example `devfeed-worker --queue article-analysis`.
Set the same routing configuration on every publisher, scheduler and worker.
The destination must be serviced by a deployment; configuring an override does
not automatically create or scale that deployment. `partner-pipeline`,
`partner-evaluation` and `recommendations` are also valid per-kind override keys.
Partner publication backpressure observes its physical queue: a busy shared
default queue can delay publication, so use a dedicated override when that work
needs an independent latency budget. Images and solver must each
retain an exclusive physical destination; configuration rejects mixing either
with a shared priority queue or another job kind. Do not
substitute the smaller discovery-only image for a general priority worker.

`compose.workers.yaml` supplies an explicit replica-count override for the three
priority deployments. For local builds, append `-f compose.build.yaml`:

```sh
docker compose -f compose.yaml -f compose.workers.yaml -f compose.build.yaml --profile ai build
docker compose -f compose.yaml -f compose.workers.yaml -f compose.build.yaml --profile ai up -d
```

For Kubernetes, release and verify the new backend image before changing routing.
Coordinate the switch on every publisher and consumer: stop dispatch during the
routing change rather than updating only a subset of publishers. Deploy the
high/default/low consumers with the same configuration and independent replica
counts; keep Images and solver consumers separate. Carry over PostgreSQL,
Valkey, Codex and public-fetch network access as required, plus
the native worker-health probes and 1,560-second drain grace. This application PR
does not change live Kubernetes deployments.

Before upgrading an existing deployment, stop every dispatcher/publisher and all
workers so the one-time transport migration can run without concurrent dequeues.
Use the new image and the same routing configuration intended for its consumers.
The migration command defaults to a read-only preview:

```sh
uv run devfeed migrate-queues
uv run devfeed migrate-queues --apply
```

Inspect the preview's source/destination counts and blockers before applying.
The command moves queued deliveries while preserving job identities, payloads,
retention and retry metadata. It refuses unsafe active/intermediate deliveries;
never force-move running jobs. Require `complete=true` after apply and zero
remaining deliveries on sources that are not configured destinations. Existing
Images/solver queues may retain queued jobs annotated in place. Intermediate and
started lists must be empty before starting the new consumers and resuming
publication. An absent old queue in the new dashboard is not proof of migration.
The application carries no alternate queue-runtime compatibility mode.

Per-kind custom destinations use the same worker runtime. For example, after
configuring both article-analysis lanes to `article-analysis`, a deployment can
copy the default worker template and select only that physical queue:

```yaml
# compose.dedicated.yaml
services:
  article-worker:
    extends:
      file: compose.yaml
      service: default-worker
    scale: 4
    environment:
      DEVFEED_WORKER_QUEUE: article-analysis
```

Pass `-f compose.dedicated.yaml` after `-f compose.yaml`. Set the routing override
on every publisher as well as every consumer, and size the default deployment
again after transferring work to its dedicated consumer. Images and solver custom
queues still require their separate credentialed runtime.

Baseline completed jobs per hour, oldest queued-job age, fresh-article publication
latency, retries, resource use and provider cooldowns. Compare representative
bursts after rollout, then tune replica counts without changing the number of
queue types. A rollback must drain the new physical queues before restoring an
older release that cannot consume them; reversing configuration alone can strand
deliveries. Autoscaling remains a separate change requiring burst and scale-down
validation.

### Inference accounting cutover

Migration 0042 stores content-free inference observations and relationship-call
reservations in PostgreSQL. Drain old inference workers, then run
`python -m devfeed_core.inference_history_import` with the former ClickHouse
connection and the target application database. The command verifies the legacy
import checkpoint, copies the active 24-hour window, compares every copied
observation, and opens count-based admission in one PostgreSQL transaction.
It can be rerun after interruption. Start the replacement workers after the
command succeeds. Provider-paced workers continue to follow provider limits and
must commit each relationship reservation before dispatch. An upgrade starting with a completely empty PostgreSQL schema initializes
the empty window automatically. Existing installations require the verified import.
The scheduler prunes at most 1,000 observations older than 30 days per tick.
