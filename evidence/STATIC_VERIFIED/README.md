# Static-Verified Evidence (`STATIC_VERIFIED`)

Static verification records facts extracted directly from downloaded production client assets without guessing unverified runtime behavior.

## Primary Static Sources & Indexes

- Client bundle: [`../../assets/index-1064.js`](../../assets/index-1064.js) (build `1064`), [`../../assets/vendor-1064.js`](../../assets/vendor-1064.js), [`../../assets/en-1064.js`](../../assets/en-1064.js), [`../../assets/styles-1064.css`](../../assets/styles-1064.css)
- Raw extracted snippets:
  - [`../../discovery/ws_controllers.json`](../../discovery/ws_controllers.json) (`250` WebSocket RPC controllers)
  - [`../../discovery/ws_controller_callsites.json`](../../discovery/ws_controller_callsites.json)
  - [`../../discovery/ws_events.json`](../../discovery/ws_events.json) (`47` typed response/push events)
  - [`../../discovery/spa_routes.json`](../../discovery/spa_routes.json) (`204` SPA routes)
  - [`../../discovery/enums.json`](../../discovery/enums.json) (`2` compiled enums)
  - [`../../discovery/fe_topology.js`](../../discovery/fe_topology.js), [`../../discovery/auth_snippet.js`](../../discovery/auth_snippet.js), [`../../discovery/routes_snippet.js`](../../discovery/routes_snippet.js), [`../../discovery/ws_manager_snippet.js`](../../discovery/ws_manager_snippet.js)
- Static call graph and evidence map:
  - [`../../protocol/analysis/STATIC_CALL_GRAPH.json`](../../protocol/analysis/STATIC_CALL_GRAPH.json)
  - [`../../protocol/analysis/CONTROLLER_EVIDENCE.json`](../../protocol/analysis/CONTROLLER_EVIDENCE.json)
  - [`../../protocol/analysis/CONTROLLER_ROLE_MAP.json`](../../protocol/analysis/CONTROLLER_ROLE_MAP.json)
  - [`../../protocol/analysis/SCHEMA_COVERAGE.json`](../../protocol/analysis/SCHEMA_COVERAGE.json) (`226` complete, `24` partial, `0` unresolved; `238` static-only)
