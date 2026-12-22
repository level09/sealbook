# Lessons and gotchas

Record a concrete failure, the canonical fix, and the checks that protect it.
Do not turn this file into a second task list.

## Evidence and review

- Private review payloads leaked when only the inbox enforced participants. Exclude
  discussion from general monitor, reveal, history and MCP paths as well.
- MCP reads returned personal values from sensitive sources in full while the
  monitor masked them, because MCP built its own rows. Every read shape now masks
  through `monitor.data.Context.masked`; `tests/test_mcp.py` pins each shape.
- Assignment checks must run when passkey options are issued and again at commit.
  Undo must check the underlying proposal, not just the review statement.
- Accepted corrections must remove predecessors from current views and origin
  support. Reproject both old and new values. Undo must restore both.
- A confirmed same-recording link changes corroboration tiers on other claims.
  Queue their actor profiles too, or freshness checks correctly hide stale vectors.
- Media review needs both sources available. Checking only the subject blob can
  reveal an erased counterpart. Media relationships stay non-citable until package
  closure covers both sources and their fingerprint basis.
- A rebuild must honor a rejected media pair in either search direction. Log the
  skipped candidate; keep the fingerprint rebuild and the human rejection.
- A partial unique index turns a concurrent insert into IntegrityError; map it to a 400 where the write
  is committed, and validate every field of a PATCH on its own, not only when paired.
- A passkey assertion signs one challenge, and every stored sig was checked against
  its own row hash, so one gesture could not sign several statements. A webauthn sig
  may now carry `batch` (1 to 512 unique ordered row hashes): its challenge is the
  sha256 of `sealbook-gesture-v1\n` plus that list as compact JSON, and the row must
  be in it (`offline_sigs.gesture_digest`). `verify_db` and offline packages check
  each row on its own. Known limitation: a package's batch lists every sibling hash,
  so it reveals how many rows the gesture wrote even when some are withheld or erased.
- Gesture undo first checked the reviewer only on review rows, and the gate honours
  any attested retraction, so anyone holding a gesture id could retract another
  analyst's incident rows. Undo now refuses rows the caller did not author.
- A finding's key state lived apart from its review, so accepting or undoing a
  finding through the plain review path would leave the key open or accepted for
  ever. The commit route now moves the key for any review of a finding statement and
  refuses a decision on a key that is no longer open.

- Never render a raw statement value. `display()` used to `str()` any value without a
  known key, so a same-person proposal printed `{'basis': [...], 'person': ...}` on
  Review and every page that showed it. `display(value, prop)` now labels each shape
  in words and never prints a structure or a `person:`, `statement:` or `blob:` id;
  pages that need more render the rich fields themselves.
- A review page that shows only the prop name ("name", "arrested at") and a generic
  file tile cannot be decided. Show the claim as a sentence with its value, the
  source at the exact span, who proposed it and who asked, or the reviewer opens
  three other pages first.

- People, Watching and Packages listed every case under a label for one, because their
  APIs took no investigation. Each list API now takes it (people through the facts'
  source, a brief through the statements it cites; an empty brief shows everywhere so a
  new one does not vanish). A page that shows a case label must send the same case.
- Notices were stored as "Request 13f6e019" so erasure had nothing to clear, and the
  bell showed that. Keep stored text bare and name the claim and its source at read
  time (`notifications.describe`), field and title only, never the value.
- A rule about what a person may ask for ("due date in the past") belongs in the
  request layer. Put in the service, it broke the demo seed, which makes overdue work
  on purpose.
- A 403 the client can predict is still a console error. Lists must carry whether a
  sensitive source is revealed in this session (`revealed`, `locked`) and the tile must
  not request it; Chrome logs every failed request whatever the code catches.
- Template and browser checks go stale quietly: the workflow check still named a
  select the review rewrite removed. Update the check in the same commit as the UI.
  Playwright `exact` role names fail on buttons with an icon glyph; match a prefix.

## Search and media

- Audio landmark selection must depend on local time, not a whole-file strength
  ranking or threshold. Otherwise an excerpt and its parent select different hashes.
- Assert a known excerpt's recovered time offset. Permissive similarity thresholds
  can make synthetic tones appear to validate a broken matcher.
- A repeated or low-information frame must not inflate visual coverage. Store real
  decode timestamps and paired sample positions, not a guessed interval.
- Negative audio offsets mean seek forward on the query side. Positive offsets mean
  seek forward on the reference side. Preview paired positions together.
- Coalesce queued actor jobs only for the same model. A running job needs a queued
  follow-up when facts change. A changed model alias needs explicit rebuild.
- Search vectors are not probabilities. DigUp's full-corpus statistical scale cannot
  be copied onto an approximate nearest-neighbor shortlist without evaluation.
- Normalized search must map back to original source offsets. Never normalize the
  stored evidence or use a shortened search string as citation coordinates.
- Apply identifier boundaries before the SQL candidate limit. Rejecting incidental
  substrings after limiting can hide a valid exact identifier.
- Backfill search keys with the same NFKC, Arabic, case and format-character rules
  as new indexing. Freeze conversion logic in the migration; test old rows through
  rollback/re-upgrade and the normal search query.
- Prepared media is still evidence-bearing data. Give each artifact a signed
  direct source link, and check every direct parent when bytes are shared. Segment
  cleanup alone cannot block access through a known artifact hash.
- A model alias and HTTP 200 do not prove that media was consumed. Ollama's
  `/v1/embeddings` rejects media; use native `/api/embed`. Distinct image/audio probes catch ignored
  inputs. Reference checks detect some same-alias drift, not all possible changes.
- Coverage must count vectors in the active configuration/reference generation.
  Historical completed jobs cannot make a new model configuration complete.
- Ledger canonicalization rejects floats. Hash reference vectors as hexadecimal
  float strings before sealing their digest with a run.
- pypdfium2 documents support a context manager, but pages require explicit close.
  Render and PDF extraction work runs outside the async request/worker loop.
- Every search embedded the query together with two image and two audio reference
  probes: about 2.5 s per query against 42 ms for the text alone. A text query only
  needs the text probes to detect drift; media consumption is checked when media is
  embedded. `embeddings.query` does this; never route a query through `call`.
- Exact and meaning hits were fused with RRF, so a meaning-only lead could outrank a
  literal hit, and one row per segment let one video's frames fill the list. Rank by
  exact signal tier first, then fused rank, and return one row per source.
- Phrase matching missed names said without a middle name ("Lina Najjar" against
  "Lina Omar Al-Najjar") and PDF lines extracted in visual right-to-left order
  ("999 الفرع"). An all-words match catches both; label it `words`, not literal.
- The people name keys found persons in any script but were never used to find the
  documents that name them, so "Lina Najjar" missed the Arabic list. Feed recorded
  spellings and gazetteer names back as needles and show which spelling matched.
- Search had no hash or file lookup, and a hash query returned meaning leads only.
- Cosine scores of irrelevant and relevant leads overlap on the demo data (0.69 for a
  place with no relevant item, 0.66 to 0.70 for right answers), as the gold set
  predicted. Keep leads unthresholded and labelled; never present a score as a
  probability.
- `stk demo-seed` never queued discovery for case-demo-01, so its register, order,
  testimony and post were not searchable; coverage reported `not_indexed` but the
  search page never showed it. The seed now queues indexing for every source it
  writes, as intake does.
- Two person records of one man at the same place and day are a shared presence to
  discovery: the demo's appeal and its recapture named Yousef as P1 and R1, and the
  run proposed "Both held at Douma". Expect this whenever duplicates are not yet
  linked; the reviewer rejects it with that reason and proposes a same-person link.
- An embedding failure aborted the whole search with 503. Exact results do not need
  the model: answer them and report the semantic failure next to them.

## Framework and UI

- Ctrl+C hung while any tab was open. Quart's Hypercorn runner waits for every
  connection before its grace timeout, and every page holds `/ws`; uvicorn waited
  forever on the monitor SSE stream. `stk run` now serves through uvicorn and every
  launch line sets `--timeout-graceful-shutdown 3`. Check with a monitor tab open.
- Test configs inherit `.env`. Pin every model/provider and auth switch on which a
  test depends; otherwise a local secret can cause a real network call.
- Fresh database fixtures can reuse user IDs while old tests leave process-global
  WebSocket queues. Isolate the registry for the review fixture, or unrelated test
  connections can trip its per-user limit. This does not change live delivery.
- Every browser mutation sends a JSON object, usually `{item: {...}}`. An empty
  Axios POST failed the global body check on media reveal.
- Capture linked statement/document parameters before filter refresh replaces the
  URL. Otherwise the detail view silently opens the default source.
- Vue cannot see page script variables from template expressions. Expose them on
  the component or global properties, and inspect the rendered result.
- Place JSON boot scripts in the Jinja `js` block, outside the Vue mount element.
- The `${ }` delimiter ends at the first `}`, so an interpolation holding an object
  literal (`${ (x || {}).y }`) compiles to a broken render function and the page stays
  on the boot frame with only "Unexpected token ')'" in the console. Move such
  expressions into a method. A server started without debug also keeps its template
  cache, so restart it before judging a template edit.
- Selectin relations load on a query, not on `add()`. Accessing an unloaded relation
  in async code raises `MissingGreenlet`; fetch it through the session first.
- SQLite migration lessons apply only to framework tests: DDL is not transactional,
  new required columns on existing rows need defaults, and batch foreign keys need
  constraint names. The evidence application uses PostgreSQL.

## Parallel work in one repository

- Several contributors committing in one working tree sweep each other's staged files:
  `git add <path>` plus `git commit` commits the whole index, including what another
  contributor staged. Commit with explicit paths, `git commit -m "..." -- <paths>`, which
  records only those paths whatever else is staged. Commits 710d231 and bbc3a69 each
  carried another task's work this way, the second while recording this lesson.
- An uncommitted edit to a shared file (`stk/cli/__init__.py`, `stk/cli/main.py`)
  vanished mid-task while someone else worked in the tree, and `stk discover` was
  briefly unregistered. Commit each edit soon after making it, with explicit paths
  (`git commit -m ... -- <paths>`), and check `git diff -- <paths>` right before
  committing so a reverted or foreign hunk is seen, not assumed.
- `acceptance/test_v0.py` runs its steps in the `ORDER` list through `load_tests`.
  pytest ignores `load_tests`, so steps ran alphabetically and consumers ran before
  producers. `acceptance/conftest.py` applies `ORDER` under pytest. Add a new step to
  `ORDER`, not only as a method.
- Removing a static fallback (the monitor gazetteer) silently emptied every track and
  map point, because nothing confirmed places yet. When a projection gains a human
  gate, give the scenario, the seeds and the local database a product path through
  that gate in the same change, and run the acceptance file, not only unit tests.
- After a migration lands, a developer's local database stays on the old revision until
  someone runs `uv run stk db upgrade`; pages then look emptier rather than failing.
  Report the upgrade with the commit. Seeds are additive and refuse an existing case,
  so a changed seed needs a rebuild of the local demo, and a rebuild drops the local admin
  login: back it up (`pg_dump`) and restore the admin row.
- `uv run alembic` in this repo can read a different config than `stk db`. Use
  `uv run stk db current|upgrade` for the app database.
- A file someone else has edited cannot be committed whole. Committing
  `EvidenceViewer.js` after one's own edit swept another task's hunks, which imported
  an untracked `focus.js`, so HEAD no longer loaded on a clean checkout. Before
  committing a shared file, read `git diff -- <path>`; when foreign hunks are there,
  build the blob with only your change and stage it with `git update-index
  --cacheinfo`, or apply your hunk with `git apply --cached`. Never chain a commit
  after a heredoc script that may fail: a failed rebuild left the amend to run on
  a newer commit by someone else.
- A temporary index copied from `.git/index` and reset to HEAD goes stale the moment
  someone else commits. Commit 33230c6 was built on such an index while 4b2270c
  landed, so it silently reverted that commit's docs (restored in b7509dd). Build
  the temporary index with `git read-tree HEAD` right before staging, record HEAD,
  and commit only if HEAD is still that commit; then point the real index at the
  new HEAD for the committed paths (`git update-index --cacheinfo`), or `git
  status` shows them as staged reverts.

## Design work

- Mockups that nobody puts in front of the maintainers do not count as approved, and a goal
  worded "backend only" kept the approved redesign out of the app. Publish or link
  mockups the moment they exist, ask for the decision, and once approved build the
  real screens before more backend.
- Drawn or generated pictures read as fake to the people this tool serves. Use real,
  openly licensed incident photographs (Wikimedia Commons, licence checked on the file
  page, credits verbatim), never tie a real place to the synthetic case's fictional
  claims, and replace them everywhere at once: site, seeds and acceptance fixtures.
- Real photos lowered text-to-image recall@1 from 0.75 to 0.50 on the four-query set.
  Report measured drops; do not tune queries after measuring.
- Design for large cases from the first screen: server-side tables, paging, sorting
  and bulk actions. Two demo cases with 34 sources hide every scaling problem.
- The jump on every page load came from `v-cloak` on the whole `#app`: until the
  scripts at the end of `<body>` mounted Vue (about 0.8 s at 4x CPU throttle), the
  first paint was an empty, unthemed white page, so a dark session flashed white and
  the shell popped in at once. Inter came from Google with `display=swap` and started
  loading only once text appeared, then swapped. CLS missed all of it, since nothing
  visible moved; a per-frame log of `#app` display, `document.fonts.status` and body
  colour showed it. The layout now paints a static frame (`#sb-boot`, same boxes as
  the mounted bar, rail, hint bar and bottom bar) and sets the theme class on `<html>`
  in the head, preloads self-hosted Inter (`font-display: optional`) and the Tabler
  font, and removes the frame on mount. Async page content that arrives after mount
  reserves its slot (the evidence coverage note, the monitor's live label and map
  attribution) instead of inserting a box above other content.

## Sheets

- A CSV is `text/csv`, so the `text/` branch queued text extraction with character
  spans. Check sheet types before generic prefixes, and take the type from the
  extension: browsers send CSV as `application/vnd.ms-excel` or nothing.
- `csv.Sniffer` picked no delimiter on a short semicolon sample. Span validation needs
  the same parse every time; the header line's most frequent delimiter decides.
- Local gemma4 12B spent the whole 4096-token context thinking and answered nothing
  (394 s, empty content). Send `reasoning_effort: none` on the local route. Even then
  two rows took over the 120 s route timeout; one row per call is about 40 s.
- The model used `seen_at` as the default for the place column: 10 of 21 position
  claims said "seen at" where the row said killed or displaced there. Saying when
  `seen_at` applies cut that to 5; the rest is reviewer work, and events carry no place.
- Adding props to `EXTRACTED_PROPS` changes the MCP tool schema; regenerate
  `tests/snapshots/mcp_tools.json` from the live `tools/list`, and mask new personal
  props in `monitor.data.PERSONAL`.

## Thumbnails

- Pillow keeps no EXIF unless it is passed back to `save`, but orientation must be
  applied with `ImageOps.exif_transpose` before resizing or tiles come out sideways.
  Test with an image whose EXIF says rotated.
- A video's first frame is often black. Sample several positions and score contrast;
  use the earliest if all are dark.
- A new worker tool needs a `policy` row (capability `thumbnail`); without it the run
  fails at the route check with "no policy". Add the migration with the tool.
- Test fixtures that write human statements need a doc_type that has a policy row
  (`register`), not an invented one.
- A rebuild guard that refuses on any pending run of a source turns every new queued
  tool into a blocker: adding `thumbnail` to `queue()` made fingerprint rebuilds
  refuse. Refuse only on a run already reading the source (`running`); a queued run
  of the same tool becomes the rebuild.

## Speech to text

- faster-whisper returns numpy floats for times and probabilities. orjson refuses
  them, and the ledger's canonical JSON refuses any float (run inputs carry the
  language to continuations). Record ms as int and probabilities as decimal
  strings; `tests/test_speech.py` round-trips a fake model's numpy output through
  `chain.canon`.
- A worker process keeps the code it started with. During this build a worker
  started mid-change claimed the first transcribe runs with half-written code and
  failed them. Restart workers after changing a tool, and when checking one by hand,
  lease the runs yourself before processing so a stale worker cannot claim them.
- The queue lease is five minutes and is not renewed. A long transcription inside
  one run would be reclaimed by another worker. Each run reads a bounded window and
  stops taking segments a minute before its lease, then queues a continuation from
  the end of its last segment, so a slow machine reads less per run instead of
  losing the run. Decoding 30 s past the window lets the segment that straddles it
  finish, so words are not cut.
- No speech is a result, not a failure: Retry would find none again, and soundless
  demo clips showed as red failures. Only a missing model, missing ffmpeg or an
  undecodable file fail.
- Content addressing means a second investigation with the same bytes gets no new
  transcription: runs are per blob. A throwaway case for measuring needs new bytes.
- Whisper writes Damascene suffixes in MSA spelling (إنّو as انه, بحرستا as بحرسته).
  Score word error after folding, and expect exact place-name search to miss
  dialect spellings.
- Whisper wrote "اشتركوا في القناة" ("subscribe to the channel") and "Thank you."
  over running water, and the old rule read any recording below 0.5 language
  confidence as Arabic, which made the boilerplate Arabic. faster-whisper's
  no_speech_prob was 0.000 on every segment with VAD and word timestamps, spoken
  or not, so it cannot tell noise; avg_logprob and mean word probability can
  (spoken -0.10 to -0.19 and 0.83 up, invented -0.63 down and 0.58 down, 2026-11-22).
  Not when the language is forced: with Arabic forced, the Arabic boilerplate came
  back confident (-0.22, words 0.82 to 1.0), so no confidence threshold drops it.
  Reading the detected language did: on the same clips Whisper then wrote unsure
  English, which the threshold drops. A recording detected as Arabic over noise can
  still get the confident line; hosted transcription is the default for that reason.
- Hosted transcribers invent too: on the same water clips Whisper large-v3 on
  OpenRouter wrote Japanese train names and Portuguese sentences, Voxtral "I'm going
  to go to the toilet", Gemini "¿Qué pasó?". Score a candidate on clips with no
  speech, not only on speech. Scribe v2 tags the sound ("[background noise]") as an
  audio event instead, which the transcript leaves out.
- Score numbers as the script spells them: hosted models write "999" and "2014"
  where the Arabic script says them in words, and plain word error then ranks the
  better model last.
- OpenRouter's speech to text answer names no served model or provider, and its
  generation record appears 6 to 12 s after the call. Record the generation id.
- A recorded hosted transcription is keyed by the source and window, not by the
  FLAC sent: the encoder may write other bytes on another machine's ffmpeg, and
  the demo server replays recordings made on a laptop.
- Browsers keep static files. After a deploy a returning browser ran an old
  `components/index.js` that referenced a deleted component and every page stayed
  on the boot frame until a hard reload. Static URLs now carry `?v=<content hash>`
  (`asset()` in `sealbook/assets.py`), versioned responses are `immutable`, unversioned
  ones `no-cache`. Module imports are rewritten by one import map in the layout, so
  new JS files are covered without edits. Use `asset('...')` for any new static URL
  in a template; a raw `/static/...` path in markup is refetched only by validation.

## Places and maps

- Alembic `op` calls apply the metadata naming convention to names already written
  in full: `create_check_constraint("ck_place_x", ...)` became
  `ck_place_ck_place_x` and the drift check failed. Wrap full names in `op.f()`.
- PostGIS adds `spatial_ref_sys`, which autogenerate then offers to drop; the drift
  check and `env.py` skip extension tables. Framework tests that `create_all` on
  SQLite cannot create PostGIS columns or generated columns calling `ST_*`
  functions, so they create `portable_tables()` only.
- Generated columns change on flush; in async code a later attribute read lazy-loads
  and raises `MissingGreenlet`. `eager_defaults` on the mapper returns them with the
  insert or update.
- Per-row correlated subqueries (source lookup, erasure check, accepted links) made
  one tile take over nine minutes at 100,000 claims. Set-based CTEs brought it to
  seconds, but the planner still estimated one row for grouped CTEs and reran them
  in nested loops (100 s); `MATERIALIZED` plus `enable_nestloop = off` for the build
  transaction gave about 1 s. Measure on the scale database before trusting a plan.
- Recomputing resolution for every tile repeats the same second of work up to a dozen
  times per view. Build the reader's model once and cut tiles from it; key it on what
  can change the map, not only the chain head, or every access log empties the cache.
- Grid clusters whose cells are not aligned to tiles lose members: a cell owned by a
  tile the view never loads vanishes (5 of 13 demo points showed at zoom 5). Make
  cells divide the tile and test that every point lands in exactly one tile.
- The Protomaps build list refuses Python's default user agent (HTTP 403); send one.

## "Open span" that did nothing visible (2026-10-24)

On a short Arabic text source, choosing a claim gave its span a faint outline and
"Open span" only nudged the page. The span offsets were right (each slices out its
value exactly, RTL included). Three causes: the action only handled time media and
PDF page numbers, so text, image and sheet sources had no behaviour at all; it used
`scrollIntoView({block: 'nearest'})`, which scrolls the page instead of the preview's
own scroll box and does nothing when the span is already on screen; and the
selected style was a 2 px outline. A first fix then zoomed images to the wrong
region, because it measured with `getBoundingClientRect` while the zoom transform
was still transitioning. Lessons: give every source kind an explicit "show" result
(centre in the pane, strong tier highlight, pulse, position), scroll the owning
container rather than the page, and measure transformed content with layout
offsets (`offsetLeft`, `offsetWidth`), never client rects. Normalised claim values
(`2013-09-17`) do not occur in the source; search for the characters the span
covers in the text it was read from (`span_blob`).

## QA pass in a real browser (2026-10-24)

- A list of tiles asked `/thumb` for every row, and text, web and sheet sources never
  get one, so each answered 404 and Chrome logged it (117 console errors on one walk).
  A missing derivative is not an error: the tile route answers 204 and the component
  skips kinds that never have a thumbnail. Sensitive tiles still answer 403 by design.
- Search merged a second probe's signal into a passage found by the first, but not
  the spelling that probe matched, so the reason read "gazetteer name undefined".
  When merging evidence for one hit, merge every field the reason reads.
- The case switcher is a shell contract (`useCase`), and pages that kept their own
  case picker (search, intake, the map) ignored it: intake defaulted to the first
  case, the map to the server's first. Every case-scoped page reads the stored case
  at start and implements `useCase`.
- A container's duration can run past the last video frame (a longer audio track,
  rounding). Sampling a frame window there decoded nothing and failed the whole
  embedding with "decoded frame has no source timestamp". An empty decode is a
  window without a frame, not a fault.
- Failure details showed whole ffprobe command lines, and Retry was offered for tools
  the server refuses to retry. The failure row says whether it can be retried, and a
  `CalledProcessError` reads as "could not decode this file".
- A confirmed sheet whose rows could not be queued (no model on an allowed route) said
  "Nothing to read", which was false. Report the reason the server gave.
- People were labelled by id slices almost everywhere because each page built its own
  label from the statement in hand, which is masked when its source is sensitive.
  One server helper (`people.names`) picks the best name the reader may see across
  linked records; pages number the rest "Unnamed person N" with a lock.
- Synthetic filler records (`storage_ref` "synthetic") have no bytes, and the content
  route raised a 500 the viewer reported as "the server did not answer". Missing
  bytes are `blobs.MissingBytes`, answered 404 `no_file`; the viewer separates no
  answer, no file, not allowed and undecodable media.
- The dev server does not reload Jinja templates; a template edit is live only after
  a restart (a Python edit restarts it). Check the served page before trusting a
  browser result.
- WebAuthn refuses an IP address as relying party ("invalid domain"). Browser tests
  that sign with a CDP virtual authenticator must use `localhost`, not `127.0.0.1`.

- The site's signature and hash checks use `crypto.subtle`, which browsers expose only on secure
  origins. sealbook.org also answered plain http without a redirect, so the checks threw. The page
  now redirects http to https before anything runs. Show model output as heard and mark its
  errors against the script; never correct it silently.

## Web research (2026-10-24)

- Vuetify styles live in CSS layers, so any unlayered rule wins. `.mon button {
  color: inherit }` in monitor.css turned the drawer's primary button inside the
  person page black on black. Mount drawers and dialogs outside the `.mon` wrapper.
- Killing `uv run stk run` left its server child listening, and the restarted server
  failed on the busy port while the old one kept serving a cached template. Stop a
  dev server you started by its port (`lsof -tiTCP:<port> -sTCP:LISTEN`), never by a
  pattern that could match another developer's server.
- A temporary index built with `git read-tree HEAD` goes stale when someone else
  commits before yours: the first version of 7488624 carried the previous
  `acceptance/check_workflow.py` and silently reverted 932be80 (amended before push), and the real index
  then showed every committed path as a staged reversal. Read the tree, stage and
  commit in one command, check `git show --stat HEAD` for paths you did not touch,
  and afterwards point the real index at the new blobs with `git update-index
  --cacheinfo` rather than any reset.
- A file removed with `git rm --cached` but still on disk comes back when committed
  with `git commit -- <path>`: a pathspec commit takes the working tree copy. The
  wrangler account cache stayed tracked that way. Untrack with `git rm --cached`,
  commit from the index, then check `git ls-files <path>` is empty.

## Disagreements and display text (2026-10-24)

- The person page flagged "seen at Aleppo" and "seen at حلب" on one day as a fork,
  then listed the pair twice (as a value and as a position) with raw statement ids.
  Track steps compared map labels, and labels are per spelling. Compare places by
  resolved id and other values by `places.normalise`, never by display text; build
  each disagreement once and name each side by its value and source file. Stories
  and the map read the same `track()` flag, so the fix lives there, and Stories now
  draws one marker per resolved place labelled with every spelling.
- The due date check compared to the UTC date, so an analyst west of UTC in the
  evening could not pick their own today. "Today" on the server is the earliest
  date anywhere (UTC minus 12 hours); the client already offers its local date.
- Desk "Findings waiting" printed place links with no separator. A `v-for` over
  links needs the same comma rule as the people list next to it.

## Relations in storage words (2026-10-24)

- The evidence page Relations tab built one "Same place" row per pair of claims and
  wrote its sentence from stored values: prop keys with the underscore replaced, a
  person id, a cosine distance. One witness listed `list` four times, a same-person
  proposal named "person a464e7a6", and a lead read "cosine distance 0.216". The 20
  row cap counted claims, so four rows from one file pushed out other files. Group a
  relation by what the reader compares (one other source and one place), cap by
  that, name people through `people.names` and props through the page's own labels,
  and keep measurements in a tooltip. Put an Arabic name inside English copy in a
  Unicode isolate, or a trailing number jumps to the other side.

## Leftovers from the display text sweep (2026-10-24)

- The Stories fix for two spellings of one place did not reach `monitor/mapview.js`,
  which the monitor and person maps share: it made one label per distinct spelling,
  so "Aleppo" and "حلب" stacked on one point. Each page had its own label loop. Key
  any per-place drawing on `place_id`, and grep every map for the same loop when one
  is fixed.
- The server fix for "today" left two client labels on the UTC date: Inbox `dueOf`
  and Review `today()` took `toISOString().slice(0, 10)`, so west of UTC in the
  evening a task due today read "due in 1 d", and east of UTC after midnight one
  read overdue a day early. A due date is a calendar day; compare it with the
  viewer's local day (`toLocaleDateString('en-CA')`), never an ISO instant cut short.
- A sweep reported a sensitive thumbnail 403 on Stories, but the request came from
  Desk: the sweep left `/desk` for Stories while Desk's recent-evidence tiles were
  still loading, so the console error landed on the next page. Desk reuses the
  Sources listing, and the `revealed` flag was set in the Sources view, not the
  listing, so Desk tiles had no lock. Read the server log for the request's page
  before trusting where a console error was attributed. The place and incident
  evidence tables and the media connections on `/evidence` still pass no lock and
  answer 403 for an unrevealed sensitive source.
- People search and the Watching picker printed an 8 character id after every name,
  because the list APIs carried nothing else that could tell two "Unnamed person"
  rows or two equal names apart. An id tells a reader nothing they can check. The
  lists now carry a hint built from facts the reader already sees (case, dates,
  first source), computed only for names that clash, and fall back to the id when
  those are equal too.
- Candidate duplicates printed "Names match" once per pair of name statements, so
  three spellings here against two there gave six identical lines with no name in
  them. The server returned raw statement pairs and the page drew one button each.
  Return what the reader decides on (the candidate, and each of its matching names
  once, as the reader may see it) and draw one line per candidate.

## Reading every screen as an analyst (2026-10-24)

- Pages wrote sentences from storage words. The Desk fell back to "read N <prop>
  values" for any prop, so a human's place confirmations read "read 2 located at
  values"; the actor label was "extract run (model)" on the person page, Review and
  the evidence page, and "import by importer" for imported claims. The canonical
  words live in one place now: `Context.actor` labels the work ("AI extraction",
  "imported with the source") with the model as `detail`, the Desk names each kind
  ("AI proposed 17 ages", "accepted 26 claims", splitting reviews by verdict), and a
  claim's provenance shows its source first.
- Sources were named by the bare seed stem ("list", "release") or a doc kind shared
  by several items ("Report" twice). `Context.doc` now carries `title`, the same rule
  the Desk used (`sources.data.title`), and the demo seed gives every source a
  distinct `context.title`. Read `title` for display and keep `file` for matching.
  A transcript's span blob has no acquisition, so name it by `mfilter.source`, or
  the reader sees a hash.
- The Desk read a notification's stored subtitle ("Request 1fbaac41"), which is kept
  bare on purpose; the bell names it at read time with `notifications.describe`.
  Every reader of a stored notification must call it.
- "across 1 mention" counted records joined by same-person decisions, which is 1 for
  nearly everyone, and documents were summed per record, so linked records counted
  a document twice. Count distinct blobs per cluster and say "joined from N records"
  only above one.
- Candidate duplicates were proposed on a name match alone, even when every compared
  field differed, and sorted by id, so an unnamed record that agreed on nothing came
  before a record agreeing on four fields. Leave out candidates that only differ
  (unless a not-same decision exists) and sort by agreement.
- `track()` flagged two same-day positions at different place ids as a fork, so
  "arrested at Harasta" and "last seen at Douma" (3.8 km) read "sources disagree".
  Positions now disagree only past the larger of the two place precisions (the rule
  `findings.near` uses for shared presence) and never for a last-seen and arrest
  pair. A last-seen and arrest pair far apart is still not flagged; that is a
  deliberate limit.
- Discover listed a finding's claims as its members, so four people showed five
  rows. Group by identity cluster and list each person's claims under them.
- Search added "near the query by meaning" to every exact hit that also had a
  vector, and returned every lead the model gave, so a name query listed a test tone
  and five photos at a flat 0.63. Drop the meaning reason when an exact one exists;
  drop leads more than 0.05 below the best score in the answer; show a band word.
- The retrieval gold set (news passages, a test tone) was seeded into the demo case,
  and the 5,000-source filler assigned work to admins. Fixtures that answer search
  questions live in `case-search-eval`; filler goes to analysts only.
- A bulk-assign notification has no subject, so the Inbox showed it as its own row
  beside the assignment it announced. It folds into the assignment rows written
  within a second of it.
- The Inbox passed `name`, `role` and `me` to `<actor-chip>`, which takes `actor` and
  `you`; Vue drops unknown props silently, so every chip read "unknown". The chip
  also printed its initials as text, so reading the line gave "A2 analyst-2 analyst
  SA you admin". Initials are drawn by CSS now; check a component's props when a
  label reads "unknown".
- Review said "No date claimed" next to "12 Feb 2014 (document date)": the check
  reports the claim's own date, the header the inherited one. Say the date comes
  from the document. A correction read "old name · name · new name" because the
  subject label is the old name; it reads "Name: correct X to Y".
- A captured web page showed its markup as text. Tags are dropped from the shown
  string only, piece by piece, so span offsets still index the stored bytes.
- `subject_label` is a pure id slice ("person a464e7"), and the evidence page and the
  monitor printed it as a group header and in review rows. Views name person rows
  through `people.names` before they leave the server, numbering the rest "Unnamed
  person N".
- The place and incident evidence tables passed no lock to `<media-thumb>`, so an
  unrevealed sensitive source answered 403. Every table of tiles carries `revealed`.
- Map place labels sat 10 px right of the point, under the 28 px cluster badge. They
  start 20 px out now.

## Renders without errors is not reads well (2026-10-24)

- Every page passed `stk smoke` and `check_workflow` while an analyst reading the
  screens found "Person a464e7a6", "read 2 located at values", "extract run
  (qwen3-vl-4b-sy-demo)", "cosine distance 0.216", "Names match" forty times, "1
  facts" and "family . 2 sentences". Those checks assert that a page loads, a flow
  completes and nothing throws; none of them reads the words. `acceptance/check_sense.py`
  now crawls the demo case at two widths and flags these classes in visible text,
  with the rules tested on plain strings. Run it after any UI change. Its first run
  after the display text sweep still found seed file stems shown as file names
  ("Photo, checkpoint_forward"), storage words on the monitor feed ("geotag run",
  "statements_written"), "overlapping 1 days", repeated activity rows on a place
  page and "family . 2 sentences" on Packages.

## Capturing pages with a local browser (2026-10-24)

- Playwright's page routing does not see redirect hops: a route that calls
  `continue_` let a 302 to a private host connect. The guard is the DevTools `Fetch`
  domain through `new_cdp_session`, which pauses every hop. A test redirects to a
  private name and asserts the server saw only the first request.
- Popups are blocked with the Chromium flag `--block-new-web-contents`. Closing the
  new page on the `page` event was too late: the popup had already requested its URL.
- `server_addr()` on each response gives the IP Chromium really connected to, so a
  rebinding host is caught after the fact even though the browser resolves its own DNS.
- Live check from this machine, run once with the capture code (no logins, no
  challenge solving). Worked: BBC article (3.1 s, 11 images listed), Al Jazeera Arabic
  article (4.9 s), Telegram `t.me/s/telegram` (3.2 s, images and videos listed), a
  YouTube watch page (4.7 s, thumbnails only; the video goes to yt-dlp), React docs as
  the script-heavy page (2.4 s). Refused: Reuters answered 401 and an X post answered
  403 to the headless browser, so nothing was captured; a Cloudflare challenge demo
  page (scrapingcourse.com/cloudflare-challenge) was recognised and refused after 10 s.
  A public Facebook page rendered (3.1 s) behind a cookie dialog, and its login form
  makes capture refuse it. Telegram and Facebook list media the page loads lazily, so
  a full-page screenshot shows only what had loaded. Nothing here is a reliability
  figure; sites change.

## YouTube through yt-dlp (2026-10-24)

- Live check from this machine, once, through the Sealbook code path (no cookies, no
  login): five searches ("حلب قصف 2016", "Douma 2018 footage", "Big Buck Bunny",
  "sourdough bread recipe", and "Big Buck Bunny" again from the drawer) each returned
  20 results in about 1 s (4.9 s for the drawer's whole send). Every subtitle read
  (5 per search) and both downloads ("Me at the zoo", 19 s; a 46 s Aleppo clip) were
  refused with "Sign in to confirm you're not a bot" within 1 to 2 s. Search pages
  and watch pages are judged separately: a working search says nothing about capture.
  Sealbook now shows one bot-check notice instead of one per card.
- Flat search entries carry no upload date. yt-dlp's `youtubetab:approximate_date`
  turns "8 years ago" into a timestamp on today's month and day, so "2016-10-25" was
  shown for clips titled 2016/7/23. Show only the year as "about", and replace it
  with the upload date when the video is read.
- "Douma 2018 footage" returned unrelated music videos after the first result; typed
  queries are not grounded, so they are shown unjudged, as for pages.
- The person page scrolls sideways at 390 px because its map section is 420 px wide,
  not because of the drawer; the drawer itself was 560 px wide and cut off at the
  left on a phone, and now takes the screen width.

## Making the screen sense check pass (2026-10-24)

- Sources were still named by their match key. The demo seed and importers write
  `context.file` as a handle ("checkpoint_forward", "list") that search and the
  excerpt link match on; uploads and captures write the real name to
  `context.filename`. The Desk, the evidence header and its notices showed `file`
  beside the title, and the whole monitor showed `file` instead of the title. Show
  `title`, and beside it only `filename`, the name a reader can check.
- The monitor feed printed storage tokens because each run tool needed an entry in
  `TOOL_WORDS` and the fallback was "<tool> run": `index`, `geotag`, `thumbnail`
  and five other worker tools had none. Stages and drop reasons
  (`statements_written`, `ocr_empty`) went out raw, and an index run's input is the
  derived text, which has no acquisition, so it showed a hash. `monitor.data.work`
  and `event_words` say them in words, a test holds every worker tool to a word,
  and the feed names a derived input by `mfilter.source`.
- A list is only as distinct as its rows. Timeline marks, pending finding bands and
  a place's signed history each wrote one sentence per statement without the thing
  that set them apart, so "Birth date, unconfirmed" or "Accepted a claim placed here"
  stood ten times in a row. Name the subject in a mark's title, give a band the
  finding's reason, and collapse a sitting (one person, one minute, or one gesture)
  into counted lines with the claims behind them.
- The People list counted identity links and superseded statements as facts, so it
  said 19 where the person page listed 18, and search counted across every case
  while the list was filtered to one. A count shown on two screens needs one
  definition: the roster now counts what the person page lists, search reads the
  roster for the searched case, and `check_sense` compares the three.
- Name hints were computed for every same-name group, so a row whose date already
  differed got "dated 2015-03-15" above the same date, and a case-filtered list said
  "in case-demo-02" on every hint. Group by what the row shows (name and dates) and
  name only cases other than the filtered one.
- The Desk findings table kept four columns at 390 px and the panel clipped the
  strength. Every Desk table folds secondary columns into the main cell on phones
  (`hide-m`/`show-m`); a new table has to do the same.


## Proactive agents (2026-10-24)

- A whole-case linker call with 11 candidates took longer than the route's 120 s
  read timeout on a laptop and failed the run. One call per run cannot scale with the
  case. The linker now asks 4 candidates per call and stops asking before the run's
  5 minute lease ends; what it did not ask is read again by the next run.
- The first real brief wrote "claims c2, c7 and c9 indicate..." because the model
  repeated the handles it was given. Say in the prompt that handles belong only in
  the citation fields, and drop any sentence whose text still carries one.
- The sensitive-value check first dropped a true sentence naming Yousef Khaled
  Al-Ali, because his name is also read from the sensitive register. A value an
  ordinary source gives too is no secret of the sensitive one; only a value known
  solely from an uncited sensitive source makes a leak.
- A shared presence and a candidate incident over the same people, place and month
  gave two identical connection lines and two next steps. Merge them as the Desk
  does ("also proposed as").
- The demo looked like it lacked a link the rules miss for Yousef, but the watchlist
  matcher had already proposed it; the linker's duplicate check found the open
  same_as and kept quiet. Check existing proposals before calling a missing link a
  gap.
- A parallel commit carried this work's `display()` branch for `Prop.RELATION`
  before the prop itself was committed, so HEAD briefly referenced a missing enum
  member. Committing a whole file with someone else's uncommitted hunks has the same
  failure as the stale temporary index above; commit shared files by hunk.
- A test helper named `run` on an `IsolatedAsyncioTestCase` replaced
  `TestCase.run`, so the database tests silently never ran. Never name a test
  method `run`.
- A patched blob for a shared file (`worker.py`, HEAD plus this work's two lines) was
  built from HEAD before someone else committed to that file, then committed after.
  The commit silently reverted 3cbf813's extraction prompt; it was restored in the
  next commit. Build a patched blob from HEAD in the same command that commits it,
  and diff the commit against its parent for lines you did not write.

## Real OCR and extraction (2026-10-24)

- No `MODEL_*` was set locally, so `Config.RUN_MODELS` was empty and no new image or
  text was ever read; every `extract` run in the demo database was the seed's fixed
  output and there were no `ocr` runs. Fixture claims hid it. A model path counts as
  working only after a real model wrote located claims through the worker.
- A real model's claims were dropped, not wrong: gpt-4o-mini copied the format
  placeholder (`"YYYY-MM-DD"`) or the string `"null"` into `valid`, and an unusable
  date dropped the whole claim, so a run with two correctly located quotes wrote
  none. No model proposed a `name` either, since the mention already carried it.
  `valid` is now `anyOf` a digits pattern or null, the prompt spells out each field
  and asks for a name per person, and a bad date keeps the claim undated with an
  `undated` event. `test_placeholder_dates_keep_the_quoted_claims` replays the
  recorded response.
- An OCR run queued its extraction on the OCR route. Extraction has its own policy
  row (the demo keeps it local), so an ordinary photo read on the cloud queued an
  extraction the worker would refuse. Extraction now resolves its own route when the
  OCR is queued, as transcription already did.
- PDF pages were indexed but never read for claims. The pdf run now queues one
  extraction per page with text, once.
- The evidence page's Queue processing button only queued indexing and said "Queued
  no new runs", so an analyst could not tell why no claims appeared. It now queues
  OCR or extraction too, names what it queued or why nothing can run, and lists each
  read with its state, refreshed from the monitor stream until it finishes.
- Local extraction on this laptop runs at about 5 tokens a second (gemma4 12B,
  Ollama sharing the GPU with embedding calls from other workers), so a register page
  passed the fixed 120 s route timeout. `ROUTE_LOCAL_TIMEOUT` sets it, and the run
  lease grows with it so another worker never reclaims a run still waiting on the
  model.
- Local gemma4 12B repeated one claim (`detention_branch` "حلب", occurrence 2, 3, 4 ...)
  until the context ended on the demo list, with and without temperature 0. The prompt
  named props without saying what they meant, so the model had no home for "place of
  arrest". A one-line glossary per place prop and "list each fact once" made one run
  finish (23 facts in 318 s); later runs still looped, and gemini-3.1-flash-lite read
  the same text cleanly in 5 s. Pending: read list-like text per entry, as sheets read
  one row per local call, and stop a run that repeats itself early instead of after
  15 minutes.

## Merge round (2026-10-24)

- PDF pages became readable for claims, and the acceptance fake model raised
  KeyError on the transfer order's page text it had no script for; one failed run
  cascaded into 15 erroring steps. A scripted fake should answer an unknown text the
  way a model that finds nothing would: an empty list.
- The candidate-duplicate cleanup dropped every same-name person whose other fields
  all differ. That also hid the twins the scenario keeps apart on purpose. Show them
  last as "likely two people" instead of dropping them; drop nothing a reviewer
  needs to decide.
- The Sources date filter compared timestamps with a bare date, which PostgreSQL
  reads in the session zone (Europe/Berlin here), while `acquired_at` is reported in
  UTC. Rows near midnight fell on the wrong day. Build the bounds as UTC datetimes.

## Add evidence and case records (2026-10-24)

- The sheet column preview first posted its file to `/api/sheets/peek` and got 400
  "Expected a JSON object": `stk/security.py` requires a JSON body on every `/api/`
  POST. Multipart routes live under `/ingest/` (`/ingest/file`, `/ingest/sheet/peek`).
- A Vue text interpolation `${ {web: 'pages'}[tab] }` broke the whole page with
  "Unexpected token ')'": the `${ }` delimiters end at the first `}`. Never put an
  object literal inside an interpolation; use a method or a ternary.
- The dev server's reloader watches Python files only, so an edited Jinja template
  kept serving the old copy (and the old syntax error). Touch a `.py` file or restart
  after template edits before trusting a screenshot.
- The embedding server was busy with another worktree's runs and the preview's
  suggestion call waited two minutes before httpx gave up with `ReadTimeout`, which
  is not an `OSError`, so the page saw a 500. Interactive calls to a local model get
  their own short wait (20 s) and catch `httpx.HTTPError`; mapping by hand still works.
- An unsuggested column defaulted to "Do not read" and was labelled "suggested",
  which said the model chose it. A column with no suggestion stays empty and says
  "choose what it holds".
- Reading "waiting for a model" from the settings at status time contradicted the
  item once a model was set up: nothing had been queued and nothing queues it later.
  The row now says it arrived before a model could take it.
- Once batches had to name a case, `acceptance.test_v0` started queueing the linker
  and the intake brief (they need a case) against its fake model, which cannot answer
  their schema. The scenario now pins `AGENT_MODEL` off, as lessons above say for
  every env-driven switch. Its step 14 (one duplicate candidate for P1) fails on
  master 644e8d7 too; it is not from this change.
- `ReviewTest` builds the app before patching `Config.BLOB_DIR`, so `/ingest/file`
  wrote to the real `instance/blobs` while the sheet service read the test directory
  ("No file is stored"). Tests that upload set `app.config["BLOB_DIR"]` to the
  patched value.
- A sensitive sheet uploaded on the page could not be confirmed (403
  `reveal_required`), though the person had just looked at its columns. The page now
  records the logged reveal first, as the evidence page does, then confirms.

## Agents on a task queue and the Guide (2026-10-24)

- Worktrees have no `.env` and no `instance/blobs`. Tests need the env (link the
  main `.env`, it is ignored); search and the sense check need the source bytes
  (`BLOB_DIR` pointing at the main checkout's blobs).
- New tests used `@example.invalid` users; `/_test/login` accepts only
  `@example.com`, so login failed and the CSRF token lookup errored.
- A test appended to the end of a file landed inside a module-level helper, not
  the test class, and never ran. Run a new test by its full name once and see it
  reported before trusting a green suite.
- Every new worker tool needs a `TOOL_WORDS` label and every new notification kind
  a `NOTIFICATION_KINDS` entry and an Inbox label; `settle` logs and swallows a
  notify error, so a missing kind only showed up as failing tests.
- The contradiction hunter found nothing on the demo: it compared records only
  inside accepted identity clusters, and the demo accepts none. Records joined by
  an open same-person proposal are now compared as "possibly two people".
- Fixed demo answers made the screens read as analysis ("The source gives 999").
  Demo output says it is demo output, and screens group by person and fold
  repeated sensitive-source lines, or the sense check's repeat rule fails.
- A hosted model (Gemini Flash Lite on synthetic data) proposed standing matches
  that broke the question's conditions (same year for "after", another prison,
  transferred out) and wrote handles into contradiction questions. Saying the
  rule and its consequence in the prompt fixed both; the validators had already
  dropped the handle text. Results in `models.md`.
- A long smooth scroll on the showcase site landed about 1,000 px short: demos it
  passed rendered and pushed the target down. Section jumps are instant.
- Plan remote schema changes (such as dropping columns on the invite database) as a
  reviewed command that a maintainer runs against the named environment.

## Paper documents for the demo case (2026-10-24)

- Five demo sources were plain text whose claims were character spans, so the case
  never showed what a scan or a PDF looks like and OCR was never in its path. They are
  now rendered documents (`acceptance/make_demo_docs.py`): scans read by a real OCR
  answer recorded once and replayed through the worker's own `ocr` tool (provenance
  names the model and says it was recorded), PDFs read by the real PDF reader.
- pypdf writes a digit run inside an Arabic line out of order: "كنت موقوفة بالفرع 999
  بشهر آذار" came out as "...آذار999 كنت موقوفة بالفرع", so "الفرع 999" was nowhere
  in the page text. Only a line that starts with the Arabic word keeps the digits
  next to it ("999 الفرع"). The generator finds every claimed value in pypdf's text
  and fails when one is missing, so a layout change cannot silently orphan a claim.
- A pypdf upgrade can change page text without an error: 7.2.0 dropped spaces beside
  colons and slashes in Arabic lines and moved the offsets in both `expected.json`
  files. Compare `extract_text()` between versions on real PDFs before upgrading.
- A name that wraps in a PDF wraps in its text layer ("Al-\nAli"), and the claim
  quote no longer matches. Names sit in `white-space: nowrap` spans.
- Text read from a file (PDF page text, OCR text, a transcript) has no acquisition,
  and `Context.doc` treated a blob without one as sensitive. While most names also
  came from plain text sources nobody saw it; once the note and the statement were
  PDFs, their people showed as "Unnamed person" on People, Desk and search, and the
  monitor titled the page text by its hash. `Context.load` now maps derived text to
  the file it was read from (`filter.source`), so it takes that file's title and
  sensitivity. `test_demo_seed` checks a name read only from a PDF shows in search.
- An ISO date in an RTL page renders day first ("12-02-2014") unless it is isolated
  (`<bdi>` with `direction: ltr`). OCR still wrote the header date day first, so that
  one claim falls back to its box on the scan. Match OCR values on their own line
  (row, letterhead, label), never the first hit anywhere: the stamp repeats the date.
## Agents page and Noticer (2026-10-24)

- The "Connected agents" page listed only MCP assistants, so an analyst saw an empty
  page while six agents worked for them. Name a page after what a person expects to
  find there, and show the app's own agents first.
- A lone first name matched half the case through the normaliser's ordered match
  ("سامر" against "خليل سمير القاضي"). Name variants need two names on each side.
- A moderate lead by meaning alone was 40 of the first 96 whole-case candidates and
  almost never meant anything. It now only adds weight beside another signal.
- `nearest` read the request session for reveals, so the worker could not call it.
  Split the probe (`near_pairs`) from what a reader may see.
- A frozen dataclass with a dict field is unhashable; collect claims by id.
- A scratch script named `queue.py` shadowed the standard library's `queue` and
  broke Quart's import. Never name scripts after standard modules.
- Gemini Flash Lite called two captures that differ in one sentence "identical".
  The signal text is shown beside each item so the reviewer sees what was measured.

## Moving from the stk 16 fork to the stk 17 package (2026-10-25)

- Alembic autogenerate leaves out a `CheckConstraint` passed inside `Column(...)`
  (anchor, mcp_token and principal `kind`), and writes custom column types by module
  path with no import (`pgvector.sqlalchemy.bit.BIT`, `sealbook.places.models.Geo`).
  The fresh `sealbook_0001` adds the three checks by hand and spells PostGIS types
  out locally. Proof was a schema dump of a database built by the 28 old revisions
  against one built from empty, with column order normalised: identical, and the
  policy, role and place kind rows match.
- A model's expression index (`ix_acquisition_investigation`) is autogenerated; only
  triggers, the trigger function, extensions and reference rows needed raw SQL. Copy
  raw SQL from the database (`pg_trigger`), not from the old revisions: the anchor
  and ledger revisions guarded different tables than a first reading suggested.
- Two lineages make `head` ambiguous. Tests and scripts upgrade to `heads`, and
  `build_alembic_config(app, url)` needs an app, so tests that migrate before they
  build their own app pass the module-level `sealbook.app.app`.
- Tests that upgraded to an old revision, inserted rows and upgraded again tested
  data migrations that no longer exist. They were removed with those revisions.
- `stk verify` runs stk's own checks against the app, and one asserts `GET /` is 200.
  Sealbook redirects `/` to the Desk or sign-in on purpose, so that check fails.
- stk's templates win only when the app has no file at the same path. Templates the
  fork never changed were deleted so stk's copies serve; a deleted fork file (the
  old favicon, stk's nav components) is served from stk again but nothing links it.

## Linker and extraction checks (2026-10-29)

- A per-kind cap applied before filtering known links made every run re-ask the
  same candidates. Filter, then cap, and record what the model declined.
- An extraction prompt that says every person gets a name makes a mid-size model
  invent people from text with none: headlines, outlets and hashtags became people.
  A mechanical guard catches links, hashtags and sentences, not outlets; the
  frontier models did not invent them at all. Measure invented people per model.
- `stk places import` of a whole country into an empty database passed asyncpg's
  32,767 parameter limit through one `IN` list; pass one array parameter instead.
- An OpenRouter key limit surfaces as 403 "Key limit exceeded" on every route and
  looked like slow models; read the run error before blaming the provider.

- The site's film would not play inline on an iPhone while plain desktop and
  emulated phones played it: a `<track>` on the `<video>` made iOS refuse the whole
  film. Bisect with one attribute per test video on the real device; the captions are
  now drawn over the film from the WebVTT file.

- A voice note uploaded to production was stored as a file nothing reads, while the
  same upload was read as audio on a Mac: Python's `mimetypes` takes extra types from
  the system (`/etc/apache2/mime.types` on macOS), and the slim container has none, so
  `.ogg`, `.m4a`, `.amr` and `.flac` are unknown there. Check type guessing inside the
  production image, and list the formats the product depends on.

- A correct cause-of-death quote from a scanned report was rejected as `no_span`: the
  OCR text wrapped the sentence onto a new line where the model's quote had a space,
  and the extractor and the first pass matched quotes with an exact `str.find`. Every
  quote now goes through `ledger.span.locate`, where any whitespace run matches any
  other. Match model quotes against OCR and transcript text through that one helper.

## Reading sources and comparing them (2026-11-22)

- Claims no model read showed as "AI sheet extraction" or under a seed's model id
  ("qwen3-vl-4b-sy-demo"): the proposer label was the tool's name and the detail the
  run's `model_served`, which a seed or a replay fills like a live run. A seeder now
  marks how a run was answered in its inputs (`answer`: `recorded`, `fixed`, `case
  file`) and `monitor.data.answered` reads that, never the model id, for the
  evidence page, Review, the Inbox and the Guide's proof.
- A voice note's "Jo" heard as "Joe" became a person "Joe" whose name rested on
  "printed text": extraction took the evidence kind from the model, which only ever
  sees text and cannot know it was spoken. The worker now knows a transcript by its
  source (an audio or video acquisition), writes its claims as `spoken` and marks a
  name `heard`, so screens read "heard as" and a matcher can weigh it below a
  written name.
- Extraction recovered none of the 34 places in never-there where a statement puts
  a person somewhere on a day ("I was at my sister's house from six until past
  midnight"), so the alibi had to be planted: the prompt defined `seen_at` as
  "where they were seen", which a first-person or reported account never reads as,
  and the schema had no field for a time of day. `seen_at` is now where a named
  person was, by any account, with `time` and `account` on every fact; recovery
  went from 118 to 148 of 152 with no invented person on the extraction check.
  Re-record every case whose recordings hold an extraction when the prompt moves.
- The contradiction hunter flagged Jo at the market at 09:40 and home that evening
  like a broken alibi, in every live trial: `_apart` compared days and places, the
  claims carried no time of day, and the photograph's capture time was never read.
  Places now carry `time`, `monitor.data.apart_why` compares the clock against the
  distance at `method/travel.csv`'s speed and says why a pair was raised, and a
  photograph's own place and time sit beside a side as context about the device.
- The gap finder missed a driver named in the logs every working day who then
  vanished from them: it watched only after an arrest, detention, last-seen account
  or missing report, so a routine that stops needed a statement to be seen. It now
  measures each person against their own routine; a planted non-gap that only a
  plan recorded (leave on the roster) had to become a dated claim to stay closed.

- A case's To do and Overview listed review requests from another case: `todo.asked`
  was the one query on those pages that took no investigation, and every sibling
  did. A function a case page calls takes the case; a test with two cases catches
  the one that forgets.

- "Where this case stands" read "0 accepted" beside a conclusion resting on 9
  accepted links: the panel counted only facts about people, while a conclusion
  cites claims of any subject, links and findings. Count a summary from the same
  rules as what it summarises (`conclusions.citeable`), not from a neighbouring page.

- Maps of invented places were dots on blank grey and a case with no places drew
  Syria: every map started at a hard-coded Syrian view and region outline, and a
  place had no way to say it was invented. A map now starts from its places or says
  in words that it has none, and an explicit `place.fictional` turns it into a
  schematic. Never infer "invented" from coordinates.
- Pages showed "person 922a53", slugs and hash fragments where names exist: each
  page labelled rows itself and only the monitor ran the shared naming
  (`people.names`). `statement_rows` now names person subjects for every caller,
  and a page reads a case by its name (`caseName`, `Case.name`).

- The Arabic father إلياس (Elias) keyed as `s` and ruled two true pairs out in
  four-names: `name_keys` normalised إ to ا before it stripped a leading ال as the
  article. The article is written with a bare alif, so a hamza is read before
  normalising, and a bare ال now tries both readings. Read orthographic signals
  before the normaliser folds them away.

- The passport's "KASSAR / ADRIAN" matched nobody, and four-names needed a
  hand-written `recognise` step: the name match is ordered (Ali Hasan is not Hasan
  Ali), and nothing read the slash or comma that marks surname first. Such a name
  is now put in natural order (`search.arabic.natural`) before any name is keyed or
  compared. Read the separators a document uses before treating word order as
  meaning.

- A driver joined from 86 log lines was labelled "A. Vesk" although
  "Aron Vesk" was in the cluster: `people.names` took each member's best name and
  then the member that sorted first by random id. Rank every member's spellings
  together (`people.label_rank`), and give a tie-break a meaning before an id.

- Review's identity card read "1974" against "19 Aug 1974" as differ, and the
  person page's Candidate duplicates did the same, while the linker counted them as
  agreeing: each view had its own text or value-key comparison, and the card split
  the cited claims by record, not by joined person. One function
  (`people.agreement`, on `people.same_value`) now serves all three. A view that
  explains an agent's decision must call the agent's comparison, not restate it.

- never-there's voice note made a person "Joe" for Jo, and every name matcher would
  have weighed that spelling like a printed one. A heard name now carries `heard`
  through `read.Claim`, the linker, reading, Candidate duplicates and the label
  rule: it supports a proposal only beside an agreeing field, never rules a pair
  out on spelling alone (same consonants), and says "heard as". Carry a value's provenance into every comparison of it.

- Seeding old-footage hung for twelve hours: the `read` step replayed one clip's
  transcript on its own session, which took the ledger's advisory write lock, then
  handed the next clip to the worker's `process`, whose own session waited on that
  lock forever. Commit the seeding session before any call that opens its own
  session and appends, and run a long seed under `timeout` so a hang fails loudly.
- A court package shipped every file its rows reached, sensitive ones included, with no
  decision on record: the audience profiles decided props and "blobs or not", and
  nothing in the build read the acquisition's sensitivity that every reading screen
  masks by. A new path out of the app (an export, a package, an API) must ask the same
  sensitivity question the screens ask, and default to withholding.

- old-footage's conclusion, that a clip is a copy, could not cite the match it rested
  on: `conclusions.citeable` knew claims, links and findings, and the package listed
  `media_match` as never citable, so the seeder accepted the copies and cited two
  captions instead. When a new decision type rests on evidence, list every kind of
  accepted statement a person can sign and check the citer reaches each.

- never-there's conclusion finds against Mara's own Brindle Cross claim but could
  not name it: a citation had one meaning, "rests on", so citing the claim it
  disproves would have read as resting on it, and the claim was left out. A
  citation that can mean more than one thing needs its role stored with it
  (`contradicts` beside `rests_on`), with each role's own standing rule.

- The linker called the Quill sisters cellmates: its rule for people placed
  together counted `seen_at` as being held, because one constant (`HELD`) served
  both "where a person was" and "what makes a detention". The label now needs a
  detention claim on a side (`DETENTION_PROPS`), and discovery's "held at" too.
  When a rule widens what it gathers, check that every label drawn from it still
  holds for the new members. The planted counts moved only in never-there (3
  cellmate to 3 seen together) and unwritten-name (12 to 12); the default case's
  one cellmate is a detention pair and stayed.

- Review's card called Tanner's Row at 21:52 and Brindle Cross at 23:30 a conflict
  while the contradiction hunter, reading the same claims, did not: the card asked
  `places_apart` with no time, so the day alone decided, and the watch matcher and
  the person page's disagreements each kept their own text comparison. The fix was
  the 2026-11-22 lesson above applied again: views call `apart_why` and
  `people.agreement`. Grep for every caller of a comparison when the agent's rule
  gains an input (here, the time of day), not only the agent.

## Hosted models without a strict zero-retention endpoint (2026-11-22)

- Every live upload failed with 404 "No endpoints found matching your data policy"
  while the demo kept working: the account is set to ZDR only, Google's
  zero-retention endpoints all carry Safety Retention, and the cases replay
  recorded answers, so nothing ran the configured models. `provider.zdr` passing
  once is not a guarantee; `tests/test_zdr_models.py` now reads OpenRouter's public
  endpoint list and fails when a configured hosted model has no endpoint with
  `safety_retention: false`.
- Measuring 19 OCR models and six first-pass models used the last USD 3.30 of the
  key's USD 50 limit, after which every call answered 403, the cases could not be
  re-recorded and the live test failed. Read `GET /api/v1/key` (`limit_remaining`,
  which lags by minutes) before a comparison, run the cheap models first and the
  dear ones on a subset, and keep enough for the recordings the choice forces.
- 2026-11-22: a new OCR model can move extraction without any extraction change.
  GPT-6.2 Sol broke the never-there voice note sheet's lines differently from
  Argon, and Claude Haiku 5.5 then gave "the yard on Tanner's Row" no time twice
  in a row. Re-run the case tests after any OCR swap, not only after a prompt change.
- 2026-11-23: the app font moved from Inter to IBM Plex Sans, the public site's face,
  which has an Arabic companion. Adding Plex Sans Arabic with its own weight range
  (400 for 100 to 449, 500 above) hid the Latin face in Chrome: `document.fonts` left
  it unloaded and every Latin glyph fell back. Chrome joins `unicode-range` faces of a
  family only when their weight descriptors match, so every face now repeats the same
  two ranges, the variable Latin file listed under both.
- Ask this case and standing questions screened one call per person. A 222-person case
  spent the time budget on round trips: 108 calls read 193 of 428 claims and the answer
  said 235 were not read in time (production, 2026-11-25). Packing people into calls of
  12 read all 428 in 38 calls and 41 s. Raising the answer cap from 200 to 500 to fit
  the 403 the screen kept made a broad question come back empty (2026-11-28).
- The case question agent saw each claim's `about` but not that an accepted join put
  several spellings under it, so on case-four-names it said no claim decided whether
  the supplier was the consultant and called Velmora against Torvane a disagreement
  (Torvane is the surveyor, another man). Listing each joined person's spellings fixed
  both; it then returned no sentences for "where was Adrian Kassar born" until told to
  answer for each person a name could mean (2026-11-28).
