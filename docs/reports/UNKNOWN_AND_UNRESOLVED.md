# Unknown and Unresolved Surfaces

## 1. Static Mapping Completeness

- **Complete (`226 / 250`)**: Direct `new <Class>(...)` or `new <Class>` call sites with literal object or `null` request arguments.
- **Partial (`24 / 250`)**:
  - **14 `Fetch*TableWS` controllers**: Invoked dynamically via `static a64 = <Class>` on `de` table subclasses (pagination/filter object constructed in `de`).
  - **10 expression-argument controllers**: Request object is passed via a local variable or helper expression rather than an inline object literal (exact fields require tracing the caller function).
- **Unresolved call sites (`0 / 250`)**: Every controller has at least one static declaration and reference site in `assets/index-1064.js`.

## 2. Communication Classification Unknowns

- **1 controller** (`unknown` in [analysis/SCHEMA_COVERAGE.json](../../protocol/analysis/SCHEMA_COVERAGE.json)) could not be unambiguously classified as `request-response` vs `fire-and-forget` from its single-argument expression call site.

## 3. Unobserved Runtime Surfaces

- **238 static-only controllers** (gameplay, authenticated economy, duels, admin/moderation) were not invoked under non-destructive guest constraints.
- **45 typed events** and **3 protocol events** (`connect_error`, `session_revoked`, `server_error` in Run #2) remain unobserved in the normalized Run #2 capture.
- **2 controllers** (`GetAllEventsWS`, `GetArenaDataWS`) timed out after 6s in selective verification; this does not imply they are unsupported.
