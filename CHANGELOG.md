# Changelog

Application releases and Alembic schema revisions are separate identifiers.

## 0.4.2 — 2026-12-17

### Enhancements

- Publishers’ original headlines and summaries can now be used without generating AI titles, summaries or search descriptions. Automatic topic matching, tagging and article classification remain available.

## 0.4.1 — 2026-12-15

### Fixes

- Feed updates, new topic reviews and relationship checks can now start while a large batch of older articles is being rechecked. Older articles still get regular processing time.

## 0.4.0 — 2026-12-14

### Enhancements

- Articles can match a specific project through its name, aliases, documentation, repository and related technologies.
- DevFeed can discover new topics in published source material and verify their names, aliases and official sites before adding them to the catalog.
- Editors can review more precise topic relationships, including integrations, plugins, forks and successors, with the source and any platform or version restrictions alongside the decision.

### Fixes

- Newly discovered articles can start processing while older articles wait for evidence. Articles awaiting a topic get another check when the topic is approved.
- A supporting technology keeps its secondary role while a missing project awaits review.
- Article processing reuses valid completed steps and avoids repeating work for unrelated catalog changes.
- Relationship research moves on after checking a topic, even when a bulk catalog edit changed its details.
- Relationship reviews distinguish unavailable evidence from a source that contradicts a proposed link.

## 0.3.1 — 2026-11-28

### Enhancements

- Hardware Today branding now follows readers and administrators through sign-in, navigation, search, profiles and shared cards.
- Hardware Today can measure reader activity through its own Google Tag Manager container.

### Fixes

- Hardware Today evaluates articles for their electronics and embedded engineering content, including technical vendor announcements.

## 0.3.0 — 2026-11-27

### Enhancements

- Run Hardware Daily alongside DevFeed with a separate source catalog and hardware-focused source assessments. Its reader, sign-in screen, and shared links use Hardware Daily branding.

### Fixes

- Tag search rejects invalid search text before querying the database.

## 0.2.2 — 2026-11-27

### Enhancements

- Reduce Valkey writes by enabling lossless compression for large cached responses after upgrading all cache readers.

## 0.2.1 — 2026-11-26

### Enhancements

- Reduce idle CPU for self-hosted Codex by serving health checks from the running bridge. Each check verifies that the upstream server is ready and the private socket accepts connections.

## 0.2.0 — 2026-11-26

### Enhancements

- Store partner reporting history and AI usage in PostgreSQL. Partner accounts keep their historical totals, and relationship research and verification share a rolling 24-hour call budget.
- Follow pagination links through public feeds and directories. Empty source views are excluded from search indexes, and missing continuation pages return HTTP 404.

### Fixes

- Record a partner receipt and its measurement together so retrying a request credits it once.
- Keep published articles visible while a replacement is being prepared, and restore article actions after an engagement request fails.

### Upgrade Notes

- The reader leaderboard, article-open counts, trending views, search analytics and warehouse-only admin reports are retired. Reader progress, article search and partner reports remain available.
- Existing installations must drain old writers and import partner history and the active AI budget window before restarting on PostgreSQL. Keep the ClickHouse data available through verification.

## 0.1.8 — 2026-10-30

### Enhancements

- Load the Columns workspace only when opened, reducing the JavaScript needed to display ordinary web feeds.

### Fixes

- Refresh administration queue counts before slower pipeline-card repairs, so started queue snapshots finish promptly without waiting behind unrelated report work.
- Recover pipeline cards reliably in large article archives without repeatedly timing out on the same page.

## 0.1.7 — 2026-10-30

### Fixes

- Keep administration queue counts, pipeline cards, and feed/topic reports updating during continuous background publication, and preserve queue refresh progress when a slower card refresh needs to retry.
- Recover retained publication and completed-job observations after analytics delivery interruptions, and keep short-lived workers from spending their delivery window rebuilding pipeline cards.
- Keep completed topic decisions in reports after proposals are removed, and retry temporary AI-usage recording failures without repeating AI requests.

### Upgrade Notes

- Allow retained-observation repair to finish before purging PostgreSQL source records. Already-removed records and overwritten older attempts cannot be reconstructed.

## 0.1.6 — 2026-10-30

### Enhancements

- [#318](https://github.com/abhi1693/devfeed.tech/pull/318) - Organize background work into high, default, and low priority queues with independent worker capacity and configurable dedicated queues for each job kind.
- [#323](https://github.com/abhi1693/devfeed.tech/pull/323) - Open Google's Preferred Sources selection from article previews, with controls that follow your theme on the website, Chrome, and Edge.

### Performance Improvements

- [#318](https://github.com/abhi1693/devfeed.tech/pull/318) - Reserve capacity for fresh article processing and interactive feed preparation while notifications run on low-priority workers.
- [#318](https://github.com/abhi1693/devfeed.tech/pull/318) - Keep worker control and queue dispatch from stalling on slow services, and let other partner jobs progress while a contended job waits to retry.

### Fixes

- [#318](https://github.com/abhi1693/devfeed.tech/pull/318) - Preserve queued jobs and retry state during the priority-worker upgrade, prevent competing partner publishers from overfilling shared queues, and give pipeline stages fair access to available capacity.
- [#319](https://github.com/abhi1693/devfeed.tech/pull/319) - Show a retryable error when an overview chart query fails while continuing automatic retries for reports that are still preparing.
- [#321](https://github.com/abhi1693/devfeed.tech/pull/321) - Correct stale running-job counts and pipeline cards after missed analytics updates, and show when current views are catching up or stale.
- [#322](https://github.com/abhi1693/devfeed.tech/pull/322) - Apply the selected reporting period to reviews, queues, feed health, and topic demand, and advance relative ranges such as Today together at UTC midnight.
- [#323](https://github.com/abhi1693/devfeed.tech/pull/323) - Keep profile icons and favicons available in the packaged Chrome and Edge extensions.
- [#317](https://github.com/abhi1693/devfeed.tech/pull/317) - Remove Faro browser telemetry and its collection endpoints from the reader and administration app.

### Upgrade Notes

- Apply PostgreSQL migration `0039` and ClickHouse migrations through `0004` before starting the updated applications. Keep the analytics process running after historical import, using a direct PostgreSQL connection or session pooling for current-state reconciliation. Follow the [analytics rollout guide](apps/admin-api/ANALYTICS.md#compose-and-rollout).
- Stop all job publishers and workers before changing queue routing. Review `devfeed migrate-queues` with the intended configuration, run `devfeed migrate-queues --apply`, and require `complete=true` before starting the new consumers and resuming publication. Active jobs must finish or be recovered before migration; follow the [priority-worker upgrade guide](apps/aggregator/README.md#priority-queues-and-dedicated-overrides).
- Deploy separate high, default, and low consumers, and provide a consumer for every `DEVFEED_JOB_QUEUE_OVERRIDES` destination. Keep Images and solver queues isolated with their existing credential boundaries.

## 0.1.5 — 2026-10-28

### Enhancements

- Move administration analytics and historical reports to ClickHouse, with automatic historical import and charts that retry independently while reports are preparing.

### Performance Improvements

- Reduce PostgreSQL reporting load by serving administration pipelines, overview charts, and analytical totals from ClickHouse.
- Batch background job dispatch and analytics reads, and reduce idle worker polling and health-write overhead.

### Fixes

- [#310](https://github.com/abhi1693/devfeed.tech/pull/310) - Require a public display name or username for leaderboard entries and correctly identify your own ranking on web, Chrome, and Edge.
- [#314](https://github.com/abhi1693/devfeed.tech/pull/314) - Handle missing worker state safely during operational recovery.

### Upgrade Notes

- Prepare persistent ClickHouse storage and apply PostgreSQL migration `0038` and versioned ClickHouse schema migrations before starting new application producers. Deploy the new applications, drain old application and worker processes, retire the old pipeline and report projectors through their deployment configuration, then start the historical importer. Follow the [analytics rollout guide](apps/admin-api/ANALYTICS.md#compose-and-rollout).
- Update worker deployment commands to `devfeed-worker` and health probes to `devfeed-worker-health` together with the application image. Allow active jobs to drain before replacement; see the [worker runtime guide](benchmarks/worker-runtime.md).
- Back up ClickHouse, including import progress and readiness. Historical import removes legacy PostgreSQL analytics after completion; older application binaries cannot use the retired tables. Direct analytics delivery is best effort, so failed delivery can lose observations and complete ClickHouse data loss cannot be recovered automatically.

## 0.1.4 — 2026-10-25

### Performance Improvements

- [#300](https://github.com/abhi1693/devfeed.tech/pull/300) - Avoid rebuilding article pipeline cards when scheduler checks only advance the next-check time.
- [#301](https://github.com/abhi1693/devfeed.tech/pull/301), [#302](https://github.com/abhi1693/devfeed.tech/pull/302), [#304](https://github.com/abhi1693/devfeed.tech/pull/304) - Reduce database work for token-usage, publication-review, and topic-inference reports while preserving exact accounting and report results.
- [#303](https://github.com/abhi1693/devfeed.tech/pull/303) - Reduce source-filter lookup work in large feeds while preserving source visibility, ordering, and combined filters.
- [#305](https://github.com/abhi1693/devfeed.tech/pull/305) - Clean up old analysis payloads in bounded, resumable batches instead of repeatedly scanning history on every scheduler tick.

### Bug Fixes

- [#292](https://github.com/abhi1693/devfeed.tech/pull/292) - Preserve loaded articles, Columns scroll positions, open editors, and the reading-streak panel when returning to a browser tab on web, Chrome, and Edge.
- [#303](https://github.com/abhi1693/devfeed.tech/pull/303) - Keep the reading position stable when opening and closing article previews, including delayed navigation in Edge.
- [#306](https://github.com/abhi1693/devfeed.tech/pull/306) - Keep overview and blocker reports updating during continuous catalog refreshes, with explicit catching-up status and separate catalog progress.
- [#308](https://github.com/abhi1693/devfeed.tech/pull/308) - Include public readers with recorded activity in both leaderboards before they claim a username, showing their display name or Reader fallback while keeping private accounts excluded.

### Upgrade Notes

- Apply schema revisions 0035–0037 before starting the new runtimes. Pause the previous pipeline publisher and stop older schedulers before migration; verify the three retention indexes are valid before starting the new scheduler. PostgreSQL 17 or later is required for retention transaction timeouts.
- Topic-report migration 0036 briefly pauses proposal and workflow writes while backfilling indexed call facts. Deploy the updated admin UI, API, and report workers together. Coordinate application and schema rollback; downgrading cannot restore analysis payloads already removed by retention.

## 0.1.3 — 2026-10-24

### Performance Improvements

- [#288](https://github.com/abhi1693/devfeed.tech/pull/288) - Refresh catalog-dependent article cards in bounded batches without restarting full historical scans, and avoid rewriting unchanged pipeline cards.
- [#289](https://github.com/abhi1693/devfeed.tech/pull/289) - Reduce database work for token-usage charts and blocker reports while preserving exact totals and retry targets.

### Bug Fixes

- [#287](https://github.com/abhi1693/devfeed.tech/pull/287) - Keep Latest and personalized feed pagination independent of temporary failures in optional response caching.
- [#288](https://github.com/abhi1693/devfeed.tech/pull/288) - Distinguish catalog refreshes from full rebuilds, show independent article and source update times, and prevent healthy idle pipelines from appearing stale.

## 0.1.2 — 2026-10-23

### Enhancements

- [#281](https://github.com/abhi1693/devfeed.tech/pull/281) - Save Grid, List, and Stacked layouts for individual feeds across web, Chrome, and Edge, with signed-in preferences shared across devices.
- [#281](https://github.com/abhi1693/devfeed.tech/pull/281) - Build a personalized My feed Columns workspace with up to twelve independent feeds, personalized starters, drag-and-drop ordering, and per-column controls.

### Performance Improvements

- [#280](https://github.com/abhi1693/devfeed.tech/pull/280) - Keep admin article and source pipelines and Overview responsive with saved projections and reports, background refresh, and visible freshness and preparation states.
- [#281](https://github.com/abhi1693/devfeed.tech/pull/281) - Reduce repeated preference reads and recommendation rebuild work while bounding parallel column requests and retained articles.
- [#284](https://github.com/abhi1693/devfeed.tech/pull/284) - Unload inactive analysis threads promptly after requests finish while active analysis continues.

### Bug Fixes

- [#282](https://github.com/abhi1693/devfeed.tech/pull/282) - Import ICO publisher favicons into managed logos so valid icons no longer block source branding.
- [#283](https://github.com/abhi1693/devfeed.tech/pull/283) - Regenerate published article thumbnails from a saved original when derivatives need updating.
- [#283](https://github.com/abhi1693/devfeed.tech/pull/283) - Preserve reader scroll position when opening previews and navigating across web, Chrome, and Edge.
- [#285](https://github.com/abhi1693/devfeed.tech/pull/285) - Load Trending articles correctly in Chrome and Edge, including the first page and subsequent pages.
- [#286](https://github.com/abhi1693/devfeed.tech/pull/286) - Avoid unnecessary starter-column saves after manual column choices or intentional clearing of My feed have already been saved.
- [#284](https://github.com/abhi1693/devfeed.tech/pull/284) - Preserve omitted tag fields when applying partial edits, while supporting empty aliases, disabled automatic matching, and explicit removal of a topic link.
- [#284](https://github.com/abhi1693/devfeed.tech/pull/284) - Return complete errors for oversized or stalled uploads instead of resetting the connection before the browser receives the response.
- [#284](https://github.com/abhi1693/devfeed.tech/pull/284) - Keep server traces exporting after telemetry dependency updates.

### Upgrade Notes

- Coordinate migration `0034` with backend replacement because `0.1.1` services reject the new schema. Allow for review-index creation to block writes to `article_reviews`; follow the [read-model rollout guide](https://github.com/abhi1693/devfeed.tech/blob/df0576f4/apps/admin-api/READ_MODELS.md#migration-and-rollout).
- Run separate pipeline and report publishers. Complete the initial pipeline backfill and publish required reports before promoting admin readers, as described in the [worker configuration](https://github.com/abhi1693/devfeed.tech/blob/df0576f4/apps/admin-api/READ_MODELS.md#workers-and-capacity).
- Deploy the updated APIs and reader before distributing browser extensions `0.1.23`, which use the new saved layout and Columns settings.

## 0.1.1 — 2026-10-20

### Enhancements

- [#250](https://github.com/abhi1693/devfeed.tech/pull/250) - Track source onboarding in a live pipeline with profile, assessment, branding, review, and ingestion stages, plus targeted retries and readiness checks before activation.
- [#251](https://github.com/abhi1693/devfeed.tech/pull/251) - Manage article readiness through a live lifecycle board, reuse successful analysis steps after later failures, and publish only after enrichment, presentation, and image processing are ready.
- [#241](https://github.com/abhi1693/devfeed.tech/pull/241) - Choose partner import intervals supported by the account tier, from daily imports to hourly synchronization.
- [#240](https://github.com/abhi1693/devfeed.tech/pull/240) - Import larger partner catalogs with configurable page limits beyond the previous fixed caps.
- [#258](https://github.com/abhi1693/devfeed.tech/pull/258), [#260](https://github.com/abhi1693/devfeed.tech/pull/260), [#261](https://github.com/abhi1693/devfeed.tech/pull/261), [#262](https://github.com/abhi1693/devfeed.tech/pull/262) - Let automated clients discover reader API documentation, the configured sign-in provider, OAuth resource metadata, and MCP server capabilities through public discovery URLs.
- [#235](https://github.com/abhi1693/devfeed.tech/pull/235) - Audit failing publisher feeds for verified replacement candidates without changing source approval or ingestion state.
- [#277](https://github.com/abhi1693/devfeed.tech/pull/277) - End the provider SSO session when signing out and honor provider logout across the reader, admin, partner portal, Chrome, and Edge.

### Performance Improvements

- [#230](https://github.com/abhi1693/devfeed.tech/pull/230), [#236](https://github.com/abhi1693/devfeed.tech/pull/236), [#246](https://github.com/abhi1693/devfeed.tech/pull/246) - Reduce database work for processing history, directory counts, topic retention, and inference reports while preserving exact totals.
- [#231](https://github.com/abhi1693/devfeed.tech/pull/231) - Limit workload aggregation to active jobs and completed jobs within the selected reporting window.
- [#234](https://github.com/abhi1693/devfeed.tech/pull/234), [#239](https://github.com/abhi1693/devfeed.tech/pull/239) - Reduce repeated visibility and filtering work in source filters and broad personalized recommendation queries.
- [#233](https://github.com/abhi1693/devfeed.tech/pull/233) - Reuse source-tag identity lookups until the tag catalog changes.
- [#227](https://github.com/abhi1693/devfeed.tech/pull/227) - Release completed analysis catalog indexes instead of retaining full generations in worker memory.

### Bug Fixes

- [#229](https://github.com/abhi1693/devfeed.tech/pull/229), [#245](https://github.com/abhi1693/devfeed.tech/pull/245) - Keep source, topic, and tag pages recoverable during temporary API failures, with navigation and retry available on web, Chrome, and Edge.
- [#278](https://github.com/abhi1693/devfeed.tech/pull/278) - Explain failed or cancelled sign-in attempts and preserve the intended destination when retrying, including browser extension sign-in.
- [#249](https://github.com/abhi1693/devfeed.tech/pull/249) - Attribute articles to their original publisher, distinguish original headlines from DevFeed previews, and publish article tags as search keywords.
- [#226](https://github.com/abhi1693/devfeed.tech/pull/226), [#247](https://github.com/abhi1693/devfeed.tech/pull/247) - Show actionable partner import and assessment errors, and display rejected, paused, and withdrawn product statuses accurately.
- [#263](https://github.com/abhi1693/devfeed.tech/pull/263), [#276](https://github.com/abhi1693/devfeed.tech/pull/276) - Keep Cloudflare's WebMCP bridge and authenticated reader navigation on configured LAN origins compatible with the script security policy.
- [#257](https://github.com/abhi1693/devfeed.tech/pull/257) - Serve the public homepage as Markdown when requested through content negotiation or `/index.md`.
- [#256](https://github.com/abhi1693/devfeed.tech/pull/256) - Publish crawler content-use preferences that permit search while declining AI training and AI input.
- [#248](https://github.com/abhi1693/devfeed.tech/pull/248) - Use consistent DevFeed favicon and touch icons in the partner portal.

### Upgrade Notes

- Quiesce source dispatch and drain older coupled source workers before upgrading the database through migration `0033`. Start the updated APIs and source/image workers before resuming dispatch; older workers cannot consume the split source operations introduced in `0032`.
- Schedule migrations `0027`–`0031` with allowance for index creation and the inference-summary backfill, which blocks ledger writes while completing.
- Register each OIDC client's back-channel logout URL and exact post-logout redirect URI, including configured reader aliases, as documented in [browser OIDC logout](https://github.com/abhi1693/devfeed.tech/blob/master/packages/http/README.md#browser-oidc-logout). Existing reader, admin, and partner browser sessions must sign in again.
- Deploy the updated APIs and reader before distributing browser extensions `0.1.22`, which use coordinated provider sign-out and login recovery.
- For MCP server-card discovery, deploy the updated MCP service first and configure the same `DEVFEED_MCP_PUBLIC_URL` on MCP and the reader. When the reader needs a private transport address, set its optional server-only `DEVFEED_MCP_INTERNAL_URL`.

## 0.1.0 — 2026-10-18

### Enhancements

- [#210](https://github.com/abhi1693/devfeed.tech/pull/210) - Discover tags through a searchable directory with A–Z filters, and follow tags to add matching articles to My feed on web, Chrome, and Edge.
- [#209](https://github.com/abhi1693/devfeed.tech/pull/209), [#210](https://github.com/abhi1693/devfeed.tech/pull/210) - Share source, topic, and tag pages using Copy link, Reddit, X, or LinkedIn, including canonical website links from browser extensions.
- [#59](https://github.com/abhi1693/devfeed.tech/pull/59) - Manage partner accounts, product catalogs, API import connections, and campaign targeting through a dedicated partner portal.
- [#59](https://github.com/abhi1693/devfeed.tech/pull/59) - Promote eligible products through contextual sponsored cards and header sponsorship, with creative previews and impression and click reporting.
- [#59](https://github.com/abhi1693/devfeed.tech/pull/59) - Upload custom product artwork and advertise manually added products without an import connection.
- [#143](https://github.com/abhi1693/devfeed.tech/pull/143) - Opt individual sources into adaptive polling to check active publishers more frequently and quiet publishers less often; the feature remains disabled by default.
- [#176](https://github.com/abhi1693/devfeed.tech/pull/176) - Allow Nick Launches to embed the public reader.
- [#179](https://github.com/abhi1693/devfeed.tech/pull/179) - Show optional platform attribution in sponsored card footers.
- [#211](https://github.com/abhi1693/devfeed.tech/pull/211) - Display a theme-aware Nick Launches recognition badge in the expanded website sidebar.

### Performance Improvements

- [#170](https://github.com/abhi1693/devfeed.tech/pull/170), [#168](https://github.com/abhi1693/devfeed.tech/pull/168), [#169](https://github.com/abhi1693/devfeed.tech/pull/169), [#167](https://github.com/abhi1693/devfeed.tech/pull/167) - Load the public reader sooner with streamed content, route-specific styles, smaller card markup, and thumbnails sized for the display.

### Bug Fixes

- [#158](https://github.com/abhi1693/devfeed.tech/pull/158) - Restore All as the default feed content filter across web, Chrome, and Edge.
- [#165](https://github.com/abhi1693/devfeed.tech/pull/165), [#164](https://github.com/abhi1693/devfeed.tech/pull/164) - Keep article search snippets focused on the selected article and distinguish homepage and Latest feed search titles.
- [#180](https://github.com/abhi1693/devfeed.tech/pull/180) - Preserve topic meaning during article classification so contextual matches stay within the topic definition.
- [#160](https://github.com/abhi1693/devfeed.tech/pull/160), [#166](https://github.com/abhi1693/devfeed.tech/pull/166) - Keep empty topic and tag collections out of search indexing and include eligible public search pages in structured data.
- [#187](https://github.com/abhi1693/devfeed.tech/pull/187), [#205](https://github.com/abhi1693/devfeed.tech/pull/205) - Preserve native reader links and keyboard navigation, and wrap long record titles within admin tables.
- Include visible avatar initials in account-menu labels for speech navigation on web, Chrome, and Edge.
- Match notification-button labels to visible badge counts while preserving the exact number of new notifications.
- Display terminal control sequences as plain text in CLI validation errors.
- Keep unsupported resource-subscription capabilities out of public MCP discovery.
- [#177](https://github.com/abhi1693/devfeed.tech/pull/177) - Qualify paid partner links across all partnership tiers.

### Upgrade Notes

- Upgrade the database through migration `0026` before starting the updated backend services. Revisions `0024`–`0026` add partnerships, adaptive source polling, and saved tag follows.
- Deploy the updated APIs before distributing browser extensions `0.1.21`, which use the new tag directory and follow endpoints.
- To enable adaptive polling, set `DEVFEED_ADAPTIVE_SOURCE_POLLING_ENABLED=true` consistently for the scheduler, ingestion workers, and admin API, then opt in individual sources. Existing sources retain fixed intervals by default.

## 0.0.52 — 2026-10-11

### Enhancements

- Filter search results by Articles, News, Tutorials, Releases, Comparisons, or Opinions on web, Chrome, and Edge; Articles now excludes the other content types.
- Load feeds, article pages, topics, and sources sooner while public data finishes loading in the background.
- Browse with smaller article thumbnails, optimized publisher logos, and locally served profile-link icons.
- Keep publisher logos available through managed image storage, with automatic imports for newly added sources.

### Fixes

- Keep sitemap requests responsive by generating inventories in the background and serving the last completed snapshot while refreshes run or fail.
- Restore feed filters, loaded articles, and scroll position when returning from article previews or using browser Back and Forward on web, Chrome, and Edge.
- Keep guests on the public home feed while account checks finish, without briefly showing personalized content.
- Show directly opened articles promptly and preserve preview cover proportions without oversized image requests.
- Keep typed search drafts intact while results for the submitted query load.
- Show the Dev Card invitation automatically only once per browser, while keeping the creator accessible from account navigation.
- Deliver GitHub profile avatars through optimized image routes and keep profile pages responsive during bursts of image requests.
- Schedule source fetches at their configured intervals after fetch completion.
- Limit X conversion reporting to readers who arrive through X attribution links.

### Upgrade notes

- Apply migration `0023` before starting the updated services to enable managed publisher logos and their image-processing queue.

## 0.0.51 — 2026-10-06

### Enhancements

- Open today's personalized Must Reads from the navbar, with up to five stable picks, recommendation reasons, reading progress, and quick bookmarking on web, Chrome, and Edge.
- Access daily Must Reads through authorized MCP agents, and inspect readers' saved selections and reading status in admin.
- Track weekly reading progress, celebrate streak milestones, and open today's Must Reads from the reading-streak panel.
- Switch between grid and compact list views beside Filters, with remembered choices across feeds, Read later, and Trending.
- Dismiss signup and Dev Card invitations for the session, with prompts coordinated around onboarding and article dialogs.
- Open the Dev Card creator directly in Chrome and Edge.
- Find account details and reading activity more easily in admin, with linked personalization counts and collapsible preferences.
- Measure public cache effectiveness and diagnose invalidation causes by route.
- View live repository security and quality indicators through OpenSSF Scorecard and SonarQube badges.
- Review backend test coverage and reader Lighthouse audits directly in pull request comments.
- Check accessibility, API compatibility, fuzzing, mutation coverage, reader properties, authenticated security, and dependency recovery in CI.
- Verify Chrome and Edge extension downloads using signed build provenance.

### Fixes

- Navigate the reader more easily on mobile, with a stacked header, direct bottom navigation, and account-menu access to secondary destinations.
- Load feeds and article previews with less initial JavaScript and image traffic by deferring hidden account tools and Dev Card invitation artwork until needed.
- Prioritize the first visible article cover, load smaller GitHub avatars, and reuse date formatters to reduce reader startup work.
- Use clearer accessible labels and headings in reader filters, date pickers, profile activity, and admin workload summaries.
- Reduce database work and temporary disk writes during search-index reconciliation and admin publication reporting while retaining exact visibility and automation counts.
- Reduce delays in automated article review as the topic and tag catalog grows.
- Keep topic edits responsive while completed article analyses prepare publication checks.
- Keep sign-in codes, state values, and authentication credentials out of request logs and browser diagnostics.
- Continue loading My feed beyond the first 24 articles in visible Chrome and Edge tabs when the address bar retains focus.
- Keep article cards readable on narrow screens, with wrapping titles and touch-sized bookmark controls.
- Scan more articles in list view with single-line titles, aligned source and date columns, and compact bookmark controls.
- Keep list-view loading placeholders aligned with the table, without flashing grid or form placeholders first.
- Keep filter choices readable in dropdowns without clipped labels or horizontal scrollbars.
- Show directly opened articles before the background feed finishes loading, and keep previews usable if that feed is slow or fails.
- Load smaller browser and extension icons, reducing favicon transfers from 348 KB to about 1.5 KB.
- Keep topic and source follows consistent during concurrent updates, failed requests, and account changes.
- Show complete top-ten leaderboards when enough eligible public profiles exist, and display a separate personal ranking only when you are outside the listed users.
- Hide admin profile and Dev Card sections until an account has a configured username.
- Keep keyboard focus inside article previews and preserve bookmark-button focus while saves complete.
- Report the deployed frontend version, distinguish collector rejection reasons, and separate streaming requests from ordinary request latency.
- Sort timezone choices and admin content-type labels consistently in alphabetical order.
- Record reader search-result clicks reliably while rejecting forged events and limiting repeated submissions.
- Reject NUL-containing or invalid Unicode text across profiles, search, imports, catalog fields, moderation, and saved filters, plus overflowing pagination inputs, before database work.
- Keep article ingestion and previews responsive when publisher text contains malformed markup.
- Release backend resources after partial startup failures and continue cleanup when another resource fails to close.
- Protect worker health markers from partial writes and unsafe temporary-file links.
- Prevent dependency build hooks from running during CI and application image installation.

### Upgrade notes

- Apply migrations `0021` and `0022` before starting the updated services to save daily Must Reads and keep topic ranking current after description changes.

## 0.0.50 — 2026-10-03

### Enhancements

- Upload or remove your avatar in profile settings. Images are sized for the account menu, public profile, and Dev Card, and new uploads replace the previous avatar.
- Compare longest reading streaks and total reading days on the leaderboard, visit ranked readers’ public profiles, and see your own ranking when signed in.
- Show the Dev Card preview on signed-in feeds until readers claim a username, with a shortcut to finish their card in Your Dev Card.
- Find the card editor under Your Dev Card in the account menu and settings navigation.
- Open your public profile from Your Profile in the account menu, or use Claim your username to finish setting it up.

### Fixes

- Simplify the reading calendar header by removing the article-count and UTC text.
- Preserve X ad click IDs through sign-up so completed registrations can be attributed to the originating ad.

## 0.0.49 — 2026-10-03

### Enhancements

- Inspect reader profiles and Dev Card choices in the admin Users view, including selected technologies, reading streaks, and preferences.
- Review saved articles, daily reading counts, and recorded original-article clicks for each user, with more account and activity columns available in the user list.
- Attribute completed sign-ups to X campaigns with optional website and server conversion tracking, disabled by default.

### Fixes

- Label the user list's activity timestamp as Last active, reflecting authenticated activity rather than only sign-ins.

### Enhancements

- Set a separate sync interval for each partner without interrupting running syncs.
- Browse partner products in a searchable table with dedicated detail pages and related listings, jobs, and evaluations.
- Sync partner products independently so a failed product can retry without repeating successful work.
- Connect launch platform partnerships to sync developer products automatically, check product capabilities, and privately evaluate article relevance.
- Browse partnership pipeline jobs and evaluations in dedicated pages with related records, matching evidence, and worker logs.
- Manage partners in dedicated list, create, edit, and detail pages, with related products and sync job logs.
- Combine matching products from multiple launch platforms while retaining each listing, attribution, and shared product exclusions.

### Fixes

- Search partner products, pipeline jobs, and evaluations using literal text, including punctuation.
- Recover partner syncs after repeated failures so corrected upstream products can be discovered.
- Refresh article matching after retrying product checks while an earlier evaluation is still active.
- Sort products by name or update time in a partner's related objects.

## 0.0.48 — 2026-10-02

### Fixes

- Protect reader and admin pages with stricter script policies and browser security headers.
- Send visitors who open DevFeed over HTTP to the secure HTTPS site.

## 0.0.47 — 2026-10-01

### Fixes

- Load feed filters faster, including language and content-type selections.
- Reduce delays between article classification and topic updates as the catalog grows.
- Reduce database work when checking searchable topic counts.

## 0.0.46 — 2026-10-01

### Enhancements

- Automatically reject pending articles with explicit publisher paywalls, including articles already waiting for a decision.
- In full automation, reject unrelated and non-article content without requiring publication-ready summaries or topic matches.
- Recover articles affected by earlier extraction limits and classification validation errors with one corrected processing pass.
- Show more precise publication blockers, including paywalls, missing topic evidence, description-only text, date exclusions, and unavailable approved sources.

### Fixes

- Preserve longer article bodies and code examples during extraction, follow verified publisher redirects, and retain richer feed summaries for analysis.
- Accept negative article classifications when unused generated prose is invalid, and avoid unnecessary topic research for rejected content.
- Hide repeat-analysis actions when the available topic evidence has not changed, and show successful rejection decisions accurately in the admin interface.
- Simplify agent approval by hiding the internal OAuth callback address.
- Include agent client icons in Chrome and Edge extension packages.
- Identify individual service instances consistently in metrics and traces.

## 0.0.45 — 2026-10-01

### Enhancements

- Connect AI agents to DevFeed through MCP to discover articles, topics, and publications without signing in.
- Authorize agents to read your personal feed, bookmarks, and followed topics and sources, or manage bookmarks, follows, and article likes.
- Choose read-only or read-write access during agent approval, with read-write selected by default when requested and a capability summary that updates with your choice. Permissions remain in effect when tokens refresh.
- Set up agent connections from the reader or Chrome and Edge extensions, and review or disconnect authorized agents from the setup page.
- Trace API requests and their database and external-service calls through native OpenTelemetry, with shared request, cache, and admission metrics.
- Preserve full request URLs and original log and browser telemetry values without automatic redaction.

### Fixes

- Recover reader navigation when a page transition stalls and restore interaction after dismissing menus, dialogs, and article previews.
- Return agents to their authorization request after browser sign-in.
- Filter public feeds by topic UUID as well as topic slug.
- Keep clipboard feedback consistent when copying article links, Dev Cards, and agent configuration.

### Upgrade notes

- Update monitoring queries to the OpenTelemetry instrument names in [Observability](packages/core/OBSERVABILITY.md#migration), and remove the retired `devfeed_core.observability_exporter` workload and its aggregate dashboards and alerts before upgrading.

## 0.0.44 — 2026-09-28

- See your current reading streak, best streak, and total reading days from the navbar.
- Find “Star us on GitHub” in the sidebar instead of the header.
- Load smaller, optimized topic logos from DevFeed, including SVG imports, with consistent logos in cards and downloads and saved-original fallbacks while variants are unavailable.
- Reduce extension storage work while browsing by batching public-cache updates and reusing unchanged records.
- Keep Dev Card text wrapping and sizing consistent between previews and shared cards, with faster layout while editing.
- Load admin dashboard panels as you scroll and pause polling for offscreen panels.
- Keep topic follow buttons, topic settings, and onboarding in sync with one shared preferences request.
- Keep likes and bookmarks loading on long feeds by fetching missing engagement data in batches of up to 100 articles.
- Match admin sign-in to the reader with shared responsive styling, direct provider options, and clear sign-in progress.
- Configure shared sign-in providers with `DEVFEED_OIDC_GITHUB_IDP_ID` and `DEVFEED_OIDC_GOOGLE_IDP_ID`, replacing the previous `DEVFEED_USER_OIDC_*_IDP_ID` settings.
- Remove the automatic welcome tour for guests, keeping the Dev Card popup.
- Load linked reader pages only when opened, avoiding background API requests from feed tags, catalogs, filters, and navigation.
- Skip the Dev Card promotion when its featured public card cannot be loaded.
- Preserve the full bio and card proportions when the Dev Card preview opens.
- Show all selected technology icons in X headers and keep logo tiles visible on light Dev Cards.
- Include available profile images on the first embedded-card request and reduce badge image size.

## 0.0.43 — 2026-09-27

- Customize shareable Dev Cards with selectable content, animated designs, visual themes, and X profile headers.
- Improve Dev Card previews, exports, public profile caching, artwork, and branding consistency.
- Enrich topic branding after identity approval and strengthen topic analysis and verification.
- Preserve Dev Card settings when updating profiles through the shared reader, including the browser extensions.

No schema migration is required. Browser-store review and publication timing remain separate from the website rollout.

## 0.0.42 — 2026-09-27

- Sign in or create an account on DevFeed with a shared form, responsive artwork, and clearer light and dark themes.
- Require a supported primary topic before a relevant article analysis can be marked ready.
- Improve topic retrieval using catalog descriptions, and separate analysis blockers in the admin dashboard.
- Upgrade locked Python and JavaScript dependencies, resolve npm audit findings, and update the Codex CLI runtime.
- Restore public developer profiles and profile settings in the Chrome and Edge extensions, including Dev Cards.
- Render developer stack icons consistently from topic icon URLs and improve their card spacing.
- Improve topic analysis and verification for development technologies.
- Release Chrome and Edge extension packages as `0.1.12`; validate extension version bumps and automate package attachment and store submissions.
- Isolate article enrichment, image processing, and source discovery in dedicated worker apps and queues.

No schema migration is required beyond the existing `0019` revision. Deploy the dedicated worker images and source-discovery consumer with this release. Browser-store review and publication timing remain separate from the website rollout.

## 0.0.40 — 2026-09-22

- Keep article preview backgrounds visible while navigating between reader content and previews, including the browser extensions.
- Keep readable articles visible while personalized feeds prepare, with responsive feed controls and clearer preparation states.
- Default anonymous Latest feeds to articles and fall back to source cover images when article metadata has no usable OG image.
- Simplify personal-feed controls and preserve their behavior across the web reader, Chrome extension, and Edge extension.
- Correct the Chrome and Edge extension package version to `0.1.11`.

No schema migration is required.

## 0.0.38 — 2026-09-20

- Persist evidence-backed AI topic assignments even when an article remains blocked for insufficient publication evidence.
- Ensure relevant articles with supporting topic matches receive a deterministic primary topic for editorial policy evaluation.
- Keep publication safety intact: insufficient, unrelated, comparison-only, and incidental-only content remains blocked.
- Include browser reader parity updates validated across the web app, Chrome extension, and Edge extension.
- Release Chrome and Edge extension packages as version `0.1.10`; browser-store publication remains separate.

No schema migration is required.

## 0.0.37 — 2026-09-20

- Add a shared “What’s new” reader navigation action linking to the hosted changelog across web, Chrome, and Edge.
- Correct reader parity verification to measure card actions against the padded content edge they are aligned to.
- Generate the hosted changelog from the published GitHub release tag.

No schema migration is required. Browser-store publication remains separate from website deployment.

## 0.0.36 — 2026-09-20

- Remove the Legal destination from the mobile reader navigation and cover the shared web and extension behavior.
- Reconcile Typesense tag counts against visible articles so hidden articles do not inflate tag totals.

No schema migration is required.

## 0.0.35 — 2026-09-20

- Add a subtle account prompt after three distinct public article views in the web reader and Chrome/Edge extensions.
- Use shared theme styling, direct account copy, and a reduced-motion-safe slide-in animation.

No schema migration is required. The prompt is shown only to signed-out readers.

## 0.0.34 — 2026-09-19

- Consolidate Chrome and Edge extension GA4 events into the website property through the existing server-side relay.
- Add sanitized extension context for browser platform, version, page category, locale, timezone and viewport dimensions.
- Track authenticated user platform activity in the existing admin "Last sign-in" field with a 15-minute write throttle.

No schema migration is required. Extension store publication remains separate from website deployment.

## 0.0.33 — 2026-09-19

- Add production-only, interaction-deferred Microsoft Clarity measurement to the web reader.
- Preserve the existing GA feature flag and privacy-safe browser extension analytics boundary.

No schema migration is required. Configure `MICROSOFT_CLARITY_PROJECT_ID` in production to enable Clarity.

## 0.0.32 — 2026-09-19

- Fix the private Search analytics dashboard query for Typesense 30 by sorting only on the supported count field and applying deterministic query tie-breaking in the API.

No schema migration is required. Existing Typesense analytics data is preserved.

## 0.0.31 — 2026-09-19

- Add a private admin Search analytics page with popular and no-result query charts.
- Enable native Typesense search analytics with retained on-volume aggregation and 60-second flushing.
- Configure the admin API and indexer to read and maintain the Typesense analytics projections.

No schema migration is required. Existing Typesense search data and aliases are preserved.

## 0.0.30 — 2026-09-19

- Add catalog search, suggestions, relevance improvements and search-query analytics across the API, reader and CLI.
- Add the first-visit web onboarding tour and remove the previous extension-install prompt implementation.
- Add migration `0017` for search-query statistics; apply it before replacing application services.
- Preserve Chrome and Edge reader transport parity and expand search, onboarding and analytics regression coverage.

No other schema changes are included. Browser-store publication remains separate from this application release.

## 0.0.29 — 2026-09-19

- Show a recoverable article dialog for temporary upstream failures, with matching retry controls on web, Chrome and Edge.
- Add missing user/admin API request metrics, embed frontend release labels, and retain sanitized admin route templates in Faro.
- Index analysis candidate terms to avoid scanning the entire article separately for every catalog entry, preserving scores and publication safeguards.
- Include progressively loaded onboarding topics, explicit article-kind approval, and recent-entry source admission checks merged since 0.0.28.
- Prepare Chrome and Edge extension packages as version `0.1.9`; store publication is separate.
- Delegate Python connection reuse to PgBouncer with NullPool, bound HTTP concurrency separately, release API sessions before transmission and retain acquisition/hold-time metrics.
- Save one or more preferred article languages per account, defaulting to English; apply them before feed and source/topic discovery pagination and remove the single-language filter.
- Add source/content filters and sorting to My feed and Latest, including Most liked, while preserving choices during infinite scrolling and recovery.
- Replace remaining source pagination buttons with infinite scrolling and load catalogs incrementally across reader settings and onboarding.
- Compare PR performance against the base revision on separate runners after application tests, alongside image builds; retain reports and treat inconclusive comparisons as non-blocking.

No schema migration is required beyond the existing `0016` revision. Coordinate the release with the GitOps PgBouncer connection policy and telemetry delivery changes. Existing topic-proposal pauses and the 30-day protected history-retention policy remain unchanged.

## 0.0.25 — 2026-09-17

- Keep reader sessions active for 30 days of inactivity, up to a 90-day absolute lifetime; renew when returning to web, Chrome or Edge tabs.
- Keep scheduler heartbeat and quota checks responsive during long dispatch cycles, with bounded stall detection.
- Reduce sitemap and admin publication-query work; avoid unnecessary personalized-feed refreshes for inactive readers.
- Improve source relevance evidence validation and reuse shared topic catalog reads during analysis.
- Offer an explicit, temporary solver retry for source add/edit browser challenges without changing approval policy.
- Accept RSS/Atom article links with spaces in their paths, including Apache Uniffle's Atom feed; retain URL safety checks.
- Follow legacy publisher redirects over HTTPS only and improve image failure diagnostics.
- Add optional Compose registry proxying, including Docker Hub library and GHCR path handling.
- Cover every source intake with regression checks requiring an explicit AI or operator approval.
- Keep articles pending when analysis cannot establish eligibility.
- Keep the login cookie bounded by the absolute session deadline and renew only server-side inactivity expiry; validate cookie tokens at the response boundary and compare complete registry components in Compose checks.
- Release Chrome and Edge extension packages as version `0.1.5`.

No database migration is required. Existing reader sessions require one fresh login when these changes are deployed.

## 0.0.24 — 2026-09-16

- Preserve standard UTM attribution through anonymous reader redirects across web, Chrome and Edge, and correctly identify Edge extension analytics.
- Remove the unused admin knowledge graph explorer, its APIs and visualization dependencies; retain topic relationships and recommendations.
- Diversify Latest feed publishers with bounded, stable batches and cover both feed modes in query-budget tests.
- Apply search filters immediately with loading feedback and theme the extension install buttons.
- Deduplicate submitted sources by resolved feed URL and automatically reject sources with verified unrelated content.
- Improve database concurrency and bound analysis history.
- Release Chrome and Edge extension packages as version `0.1.4`.

Apply migration `0014` before replacing application services. It adds nullable history-retention markers and concurrent discovery/retention indexes; it does not immediately prune history or alter publication decisions. Inspect invalid indexes before retrying an interrupted migration. Older services require schema `0013`, so readiness can briefly drop during migration and replacement; recover with schema-compatible images. Browser-store publication is separate from website deployment.

## 0.0.23 — 2026-09-16

- Allow source approval when at least 80% of sampled entries are relevant, even if the remaining entries are uncertain; retain confidence and grounded-evidence requirements.
- Research computing concepts and disciplines as valid topic identities instead of requiring a uniquely named product or organization.

No schema migration is required. Existing deferred source and topic reviews retain their state and require targeted reprocessing after deployment.

## 0.0.22 — 2026-09-16

- Let new users choose at least three topics in a simple feed onboarding modal, ordered by article count with search.
- Restore topic follow controls and preserve filtered topic destinations through guest sign-in on the website and both extensions.
- Precompute hourly shuffled personal feeds in Redis with stable pagination and an unshuffled database fallback.
- Coordinate concurrent cold sitemap requests to avoid transient fetch failures.
- Store original article images and responsive WebP thumbnails in R2 through the existing Images pipeline, with resumable backfill and a dedicated internal imgproxy service.
- Release Chrome and Edge extension packages as version `0.1.3`.

Apply migrations `0012` and `0013` before replacing application services. Configure production R2 storage and imgproxy signing credentials for the Images worker; expose the public image domain to reader APIs. Existing articles retain their original images until backfilled. Older services reject schema `0013`, so readiness can briefly drop during migration and replacement; recover with schema-compatible images. Browser-store publication is separate from website deployment.

## 0.0.21 — 2026-09-15

- Preserve personal-feed cards through extension refreshes and session rotation; put My feed first across web, Chrome and Edge.
- Offer first-time website visitors the published Chrome and Edge extensions without showing the invitation inside extensions.
- Remove obsolete personal-feed routes and root-filter compatibility redirects.
- Review vague and sensational article headlines with source evidence while preserving publisher titles; block utility pages from publication.
- Enforce reader browser parity in CI and extension validation in pre-commit checks.
- Release Chrome and Edge extension packages as version `0.1.1`.

Migration `0011` adds the nullable editorial article title. Existing content is preserved and is not automatically reanalyzed. Older APIs require schema `0010`, so readiness can briefly drop between migration and replacement. Roll forward with schema-compatible images if recovery is necessary. Store submission and approval are separate from website deployment.

## 0.0.20 — 2026-09-15

- Show live account quota usage and reset times in the AI connection popover instead of a single model name.
- Make My feed the signed-in homepage, move public browsing to `/latest`, and hide saved-article navigation when signed out.
- Keep the previous recommendation generation visible while background work prepares updates.
- Pace AI admission against the shared account weekly quota with a reserve, instead of a fixed relationship call limit in production.
- Remove the overview header's refresh button, progress text, and panel-attention summary while retaining automatic updates and per-panel error recovery.

No database migration is required; schema `0010` remains current. Production configuration increases dedicated article-analysis workers to three and enables shared weekly-quota pacing with a 20% reserve, without pausing relationships behind topic work. Provider cooldowns remain enabled.

## 0.0.19 — 2026-09-15

- Import OPML, JSON, Markdown, and URL collections through the admin interface or CLI, retaining provenance and ignoring duplicates.
- Discover and validate publisher feeds, preferring valid Atom feeds with RSS fallback. Imports remain pending until reviewed; full-auto mode uses AI review, and approval enables polling.
- Show imported and manually added sources in the same table, forms, selection, and deletion controls.
- Recover durable discovery work, expose progress, respect robots rules, and prevent duplicate rejection or obsolete enrichment results from changing the wrong source.
- Organize the admin overview into clear sections, simplify refresh timestamps, and show current queued/running work in a compact live donut and count table.
- Keep the sidebar visible during scrolling, make audience details directly visible, and remove the search-result hover background.
- Upgrade Protego to address its wildcard-matching denial-of-service vulnerability.

Apply database migration `0010` before replacing application services. Existing accounts, articles, source decisions, and preferences are retained. Older application readiness rejects the new schema, so a brief interruption is possible during rollout. Keep schema `0010` and use a compatible forward fix if recovery is needed.

Discovery/RSS challenge-solver support is not included. Sparse or uncertain source assessments remain pending for manual review. Browser-store publication is separate from this application release.

## 0.0.18 — 2026-09-14

- Add DevFeed new-tab extensions for Chrome and Microsoft Edge with the shared
  reader, account features, local routing, and optional separate analytics.
- Fix personal-feed recovery and keyboard skip navigation in extension tabs.
- Produce separate store ZIPs without the development manifest key.
- Cover both browser extensions and their DevFeed name in the privacy policy.

Rollout: update web and user API together. Configure exact extension IDs on both
services for account writes. Analytics remains separately opt-in on the server.
No database migration is required. Store publication is a separate step.

## 0.0.13 — 2026-09-14

- Fix sign-in from search and topic pages. Preserve search queries and filters through
  the login callback while retaining strict local return-destination validation.

## 0.0.12 — 2026-09-14

- Notify source submitters when their suggestions are approved or rejected, and
  recover queued notification and recommendation deliveries missing from Redis queues.
- Isolate admin reporting database connections and bound Overview refreshes with
  cached snapshots, timeouts and retry backoff.
- Let article analysis select exact evidence passages, avoiding quote-copy failures
  without weakening the evidence validation gate.
- Add follow controls to search topics and sources. Improve chart tooltips, show
  every task label, and format large token totals for readability.
- Fetch topic evidence concurrently with stable citation IDs and reuse public evidence
  for at most five minutes without renewing its source-validation timestamp.
- Preserve valid drafts when retrying malformed independent verification. Keep all
  approval, scope, evidence, revision and whole-workflow budget gates.
- Admit up to two jobs per observed available topic worker, bounded by an eight-job
  default ceiling; pause new admission during provider cooldowns. Reserve FIFO work
  while prioritizing eligible pending articles' exact tag matches.
- Add verified-decision/publication throughput charts, recorded processing times,
  queue age, observed worker availability and the effective topic admission window.

Rollout: raise the production `DEVFEED_TOPIC_DECISION_MAX_PENDING` override
from `4` to `8` with the new scheduler. Retain current replicas initially; three
healthy dedicated topic workers yield a six-job admission window. Reassess using
completion rates and worker utilization after rollout before increasing replicas.

- Expand the default AI content window to source publication dates on or after
  July 1, 2026, inclusive at midnight UTC. Topic research remains enabled;
  undated and older content remains deferred.

Rollout: change the production GitOps ConfigMap's explicit
`DEVFEED_AI_CONTENT_NOT_BEFORE` override from `2026-09-01` to `2026-07-01`
when deploying this release. Updating application defaults alone does not override
that setting. Apply it consistently to APIs, scheduler and workers; normal scheduling
can resume eligible pending articles without resetting existing deferred jobs.

Schema remains `0009`; the automatic pre-upgrade migration hook is idempotent.

## 0.0.11 — 2026-09-14

- Reuse an existing topic website before spending on model discovery. If a lookup
  is needed, request one search for URLs and fetch the pages only in the backend.
- Fit live web-tool overhead within a 40,000-token per-call guard while retaining
  the 64,000-token whole-topic budget and independent identity/scope verification.
- Let explicit budget grants adopt the current per-call guard with an audit trail.
  Keep per-job usage separate from the complete topic ledger across grants.
- Constrain evidence selectors to the saved excerpt IDs in the output schema and
  keep provenance hashes out of model prompts, preventing avoidable copy errors.

Schema remains `0009`; the pre-upgrade hook is idempotent. This corrects discovery
overhead observed during the v0.0.10 production canary. Deferred reviews retain
their spent budget and require an explicit grant or manual review.

## 0.0.10 — 2026-09-13

- Add task-based Luna routing with validation-triggered Terra escalation, explicit
  reasoning effort, and durable whole-topic processing budgets.
- Reuse primary-source evidence for minimal topic drafts and independent review;
  select exact excerpt IDs, defer unresolved reviews, and retain audited budget grants.
- Prioritize topic decisions over optional relationship expansion and cap daily
  relationship inference calls.
- Add Overview charts for per-call task/model usage, cache and reasoning tokens,
  searches, duration, outcomes, topic backlog, decisions, repeat work and escalations.
- Add repeatable whole-workflow benchmarks with frozen or live evidence, domain
  summaries, measured costs, and independent output-bound review gates.
- Correct inherited MCP configuration handling for isolated local model tests.
- Accept short, relevant article summaries without automatically rejecting the article.

The pre-upgrade hook must apply schema `0009` before new pods start. Existing
v0.0.9 APIs require `0008`, so expect a brief readiness interruption during the
schema transition. Budget/routing switches remain explicit deployment settings.
See [topic decision operations](docs/topic-decision-operations.md) for limits,
review requirements and recovery without silently resetting consumed capacity.

## 0.0.9 — 2026-09-13

- Save articles to a private read-later list and share them through copy link,
  Reddit, X and LinkedIn. Open original articles directly from cards in a new
  tab while recording views.
- Improve article modal layout, source and topic follow controls, and accessible
  reader transitions.
- Add infinite search scrolling, article thumbnails, content-type pills, filters,
  sorting and shared calendar controls that prevent future date selections.
- Default new sources to twelve-hour polling and provide a repeatable local
  development seed of published content.
- Record per-call inference tokens and costs, reduce unnecessary inference work,
  and use structured analysis fields for publication eligibility.
- Add repeatable, reviewable model benchmarks with bounded Gemini and OpenRouter
  requests. Benchmark candidates do not change production model routing.

The pre-upgrade Helm hook must apply schema revisions `0007` (bookmarks) and
`0008` (inference accounting) before new application pods start. Both migrations
add tables without rewriting existing content. Older APIs enforce their schema
revision, so allow for a brief readiness interruption during the upgrade. Keep
schema `0008` when rolling forward; an image-only rollback to `0.0.8` is not
supported by its schema readiness check.

## 0.0.8 — 2026-09-13

- Default content-based AI processing to source publication dates on or after
  September 1, 2026. Defer older and undated content without inference or editorial
  changes, retain topic/relationship research, and allow later resumption by
  changing or clearing `DEVFEED_AI_CONTENT_NOT_BEFORE`.
- Add private metrics for APIs, frontends, worker queues, database access, and
  product freshness, with bounded read-only background snapshots.
- Add sanitized distributed traces, Python and Node profiling, structured logs,
  and anonymous browser telemetry with private source maps.
- Bound production metadata queries and add twelve concurrent indexes in schema
  revision `0006`. APIs accept both `0005` and `0006` during the upgrade.
- Preserve browser trace identity across internal API calls and reject public
  metrics requests before frontend streaming starts.

Roll out the new APIs while retaining schema `0005`, retire old API replicas,
then apply migration `0006`. Keep telemetry endpoints private and choose worker
capacity from measured queue demand and drain time before production deployment.
See [observability operations](docs/observability.md) and
[worker queue operations](docs/worker-queues.md) for staged rollout and rollback.

## 0.0.7 — 2026-09-13

- Split article analysis, topic research, research verification, source analysis,
  relationships and enrichment into independently scalable worker queues.
  Preserve legacy deliveries, readiness checks, retries and exclusive job claims.
- Expose every queue and its worker capacity in admin monitoring and CLI status;
  add dedicated Compose services and a staged queue migration guide.
- Reduce admin dashboard database contention by coalescing refreshes, releasing
  connections earlier and bounding expensive JSON extraction to recent jobs.
- Reduce inference retries with catalog-constrained IDs and safe validation feedback;
  avoid unnecessary article reanalysis when unused fallback topics change.
- Keep dispatch and lease recovery metadata-only and add partial indexes for
  running-job lease scans in Alembic revision `0005`.

Deploy migration `0005` before starting this release. Upgrade mixed consumers
before producers and retain an updated `analysis` group until legacy deliveries
drain. No content or preferences are deleted. See [worker queue operations](docs/worker-queues.md).

## 0.0.6 — 2026-09-13

- Add public Terms of Service and Privacy Policy at `/legal/terms` and
  `/legal/privacy`, with navigation links, contact details and sitemap entries.
- License the project under MIT and document private vulnerability reporting in
  `SECURITY.md`. Add a contributor guide covering setup, checks and pull requests.
- Search articles, topics, sources and tags together on a dedicated search page,
  with article-first results, typo tolerance and bounded response times. Typesense
  indexing uses a durable PostgreSQL change queue and a dedicated indexer.
- Add shared infinite scrolling across reader lists, hide sources without published
  articles and introduce stable source slugs with legacy URL redirects.
- Publish cached sitemap indexes and article, topic, tag and source sitemaps with
  stable URLs, canonical links, publication dates and priorities. Add robots.txt,
  llms.txt, llms-full.txt and Markdown representations through Dualmark.
- Add the new social-preview artwork, Open Graph and Twitter cards, and JSON-LD
  structured data for public pages. Keep private and search pages out of indexing,
  and disable local analytics through an explicit runtime switch.
- Replace the oversized source chart with a compact publication donut and add
  reader-engagement charts. Improve source headers, logo contrast, content-type
  badge colors, worker names, common table cells and compact token tooltips.
- Show complete truncated article titles in accessible tooltips and preserve
  anonymous original-article click tracking with abuse limits after session expiry.
- Route browser-challenged source, article and image enrichment to a dedicated
  solver queue, with configurable solver services and bounded concurrency.
- Allow source deletion when articles or jobs reference it, repair sign-in return
  paths, preserve manual topic exclusions and improve durable queue ordering.
- Bound database connection failures and pool waits, verify recovery after pooler
  failure, move blocking API work off the event loop and complete backend request
  and response contracts.
- Standardize Python and TypeScript formatting, add scoped pre-commit checks and
  repair CI integration-test and Compose validation coverage.

Deployment requires migrations `0002` through `0004` for solver routing, the search
outbox and source slugs. Provision Typesense and its separate query/indexing keys,
run the search indexer, and enable the dedicated solver worker. Existing accounts,
content and user preferences are preserved. Automatic GitHub avatar import is not
included in this release.

## 0.0.5 — 2026-09-12

- Support Sentinel-managed Redis and Valkey across APIs, sessions, queues, caches,
  rate limits, AI cooldowns and runtime logs, with separate discovery credentials.
- Reconnect to the elected writable primary after failover while retaining the
  configured logical database, data credentials and TLS policy.
- Allow workers to release idle database connections to an external session
  pooler instead of retaining a local pool per process.

No database schema changes.

## 0.0.4 — 2026-09-12

- Load job source and article names with the job page, removing per-row browser
  requests while retaining the existing SQL query budget.
- Release database connections before job-list and source-detail response
  validation, preventing connection-pool contention during concurrent reads.

No database schema changes.

## 0.0.3 — 2026-09-12

- Replace the source-output scatter plot with ranked publication bars, visible
  source names and exact counts. Show fetch failures separately.
- Format AI token summaries and chart labels with compact lowercase units such as
  `100k` and `61.4m`, retaining exact counts in tooltips.
- Explain publisher browser challenges during feed validation instead of showing
  an unexpected HTTP 202 error.

No database schema changes.

## 0.0.2 — 2026-09-12

- Pause automatic polling, notification streams and infinite scrolling when a
  browser tab is hidden or unfocused. Resume on return while preserving displayed
  data and the saved refresh interval, including Off.
- Show daily AI token usage by job type on the admin overview, including article
  analysis, topic analysis and research verification.
- Accept empty GitHub topic aliases, retain the first 50 aliases when imports
  exceed the limit, tolerate duplicate unused metadata and explain import failures.
- Normalize topic descriptions to plain text throughout the APIs, reader app and
  administration, including older stored descriptions.
- Refresh the product README with branding, website links and workflow guidance.
- Adopt centrally maintained CI workflows for ARM64 tests, security checks and
  verified publication of all six runtime images.

No database schema changes. Existing accounts, content, preferences and AI sign-in
state are preserved.

## 0.0.1 — 2026-09-12

First release of DevFeed, a developer news aggregation and discovery platform.

- Public reader app with article slugs, search, content filters, topic/source browsing,
  Markdown, article previews, keyboard navigation, themes and loading states.
- Independent OIDC user and admin sign-in with PKCE, organization checks, secure
  server sessions, CSRF protection and role-gated administration.
- User preferences, topic/source follows, likes, personalized recommendations and
  authenticated source suggestions with feed validation and editable feed names.
- Isolated administration app with operational overview, publishing and taxonomy
  workflows, source review, user analysis, job history and bounded runtime logs.
- Durable RQ ingestion and enrichment, original-article click tracking with shared
  abuse limits, public-response filtering, and Redis response caching.
- Full automation for AI analysis, topic research, classification and evidence-based
  source approval. Uncertain or irrelevant source suggestions remain unapproved.
- Separate notification environments and credentials for reader and admin inboxes.
- Deferred GA4 integration and typed events for original-article clicks, likes,
  follows, suggestions and saved preferences, without account identifiers or free text.
- One initial database migration (`0001`), operator CLI and six independently built,
  scanned and tested ARM64 runtime images, including isolated Codex.
- Authenticated TLS transport for remote AI workers and configurable database pool
  limits for shared PostgreSQL deployments.
- Updated JavaScript/Python dependencies, Node 24 LTS images and Codex 0.154.0.
  ESLint remains on its latest compatible 9.x release because the React plugin does
  not support ESLint 10; Pydantic controls its required `pydantic-core` version.
