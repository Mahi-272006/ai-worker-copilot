# Phase 8 verification

## Scope and dependencies

The FastAPI routers call task, evidence and supervisor services. The supervisor graph
uses the shared Gemini client for routing and calls the four existing specialists.
Task and evidence services use SQLAlchemy sessions and repositories. Validation
combines deterministic checks with a Gemini completeness assessment. Task reporting
reads persisted checklist, evidence, clarification and validation records.

The staged checks covered imports and startup, component behavior, existing
functional regressions, SQLite API workflows, failure handling, offline migration
generation and local model evaluation. PostgreSQL and live Gemini were attempted.
Authentication and cybersecurity-focused review, changes and tests were not performed.

## Results

| Group | Executed | Passed | Failed | Skipped |
|---|---:|---:|---:|---:|
| Foundation pytest | 2 | 2 | 0 | 0 |
| Component pytest | 8 | 8 | 0 | 0 |
| Supervisor regression pytest | 17 | 17 | 0 | 0 |
| Selected task workflow regressions | 5 | 5 | 0 | 0 |
| API workflow pytest | 7 | 7 | 0 | 0 |
| Opt-in PostgreSQL pytest | 1 | 0 | 1 | 0 |

The supervisor suite also reported eight passing subtests. Two other task workflow
tests were not selected because they include access-control checks. The image
pipeline module is a manual runner with no pytest test functions. Root-level
manual scripts were not run as a suite. Authentication and access-control
verification remain outside this work.

Initial new-test runs failed on an incomplete mock fixture and an unhandled storage
error. The fixture was corrected and storage failures now roll back and return 503.
The affected groups passed on rerun. PostgreSQL still failed with a connection timeout.

## Database and migrations

The configured PostgreSQL connection timed out. The live revision, schema and
existing data could not be verified. No migrations were applied and no existing
database records were changed by this verification. The migration chain ends at
930c27439d62. Offline SQL generation from base to head succeeded. PostgreSQL
constraints, indexes, migration execution and row-lock behavior remain unverified.

## Functional integration

SQLite API tests exercised task identification and guidance with a mocked Gemini
route and response. Task matching used the cached multilingual model. Image, audio
and document uploads were processed and validated with external AI responses mocked.
Original uploaded bytes were retained. Missing confidence prevented acceptance.
An optional-evidence task completed its checklist and reached submitted status.
Duplicate submission was rejected. Submission did not set completion.

The shared validation service now preserves human-review requirements for extracted
measurements and uncertainty on direct validation calls as well as supervisor calls.
It also honors voice confirmation requirements. Failure tests covered Gemini timeout,
invalid routing JSON, storage failure and blocked submission. No PostgreSQL concurrent
request guarantees were established.

## Measurements

- Local multilingual evaluation: 13/13 synthetic cases correct, including English,
  Hindi, Hinglish, unknown, duplicate-task ambiguity and empty input. This small,
  hand-labeled set is not a production accuracy estimate.
- Ten in-process SQLite report requests had median 4.67 ms and maximum 12.34 ms
  in the recorded run. This is not network or PostgreSQL latency.
- Four local image fixtures decoded. The dark image triggered retake; the blurry
  image received a technical quality result of good. Component suitability
  requires separate assessment.
- Local Whisper transcribed the bundled English audio and noisy audio. The noisy
  sample returned no obvious diagnostic issues. This does not establish numeric
  accuracy or calibrated confidence.
- Live Gemini returned ConnectError. Live routing, vision, OCR and generation
  success rates could not be measured.

## Remaining work

The evidence pipelines do not populate the numeric confidence field used by
validation. The conservative result blocks required-evidence submissions unless a
valid resolution path supplies the required information. No synthetic confidence
score should be inserted to make the workflow pass. A proper review-resolution
workflow and supervisor authority remain unimplemented.

Live PostgreSQL migration and concurrency checks, live Gemini workflows, labeled
multilingual audio and image evaluation, and authentication integration remain
unverified. The backend is locally tested in the scopes above. Full end-to-end
verification and frontend readiness have not been established.
