# Route Map

Normalized route data is available in [routers/routes.json](../../protocol/routers/routes.json).

## 1. Server vs. SPA Routing Behavior

- `GET /` returns `HTTP 200` (`47,542` bytes) with SSR `#homepage` content plus the SPA shell.
- All other non-asset routes (`/new-game`, `/ranking`, `/help/gameplay`, `/logout`, etc.) return `HTTP 200` (`30,555` bytes) with the SPA shell, and are resolved client-side by `r202` in [assets/index-1064.js](../../assets/index-1064.js) via `history.pushState` / `replaceState`.
- `sitemap.xml` lists **280** localized public URLs across 10 full-site languages (`en` root, `de`, `ru`, `es`, `pt`, `it`, `fr`, `cn`, `tw`, `ja`, `ko`) plus 15 language-specific landing roots (`he`, `nl`, `sl`, `pl`, `da`, `el`, `vi`, `sv`, `cs`, `sk`, `fi`, `tr`, `id`, `ar`, `th`).
- `robots.txt` disallows `/chat`, `/chat-history`, `*/password-reset/*`, and `*/invoice/*`.

## 2. SPA Route Categories (204 Routes in `r202`)

| Category | Example Routes | Parameters |
| :--- | :--- | :--- |
| **Gameplay & Launch** | `/`, `/new-game`, `/new-game/ng`, `/start/{level}`, `/start/{level}/{sizeX}/{sizeY}/{mines}`, `/start/{sizeX}x{sizeY}/{mines}*ng*`, `/game/{gameId}`, `/game/*screen*` | `level`, `sizeX`, `sizeY`, `mines`, `gameId`, `screen` |
| **Rankings & Leaderboards** | `/ranking`, `/ranking/ng`, `/ranking/pvp`, `/best-players/*`, `/season-leaders/*`, `/best-players-{year}/*`, `/best/{time\|nf\|eff}` | `year` |
| **Player & Progress** | `/player/{userId}`, `/my-games/{userId}`, `/statistics/{userId}`, `/quests/{userId}`, `/achievements`, `/ranks`, `/talents/{userId}`, `/mastery/{gameId}`, `/winstreak/{gameId}`, `/endurance/{gameId}` | `userId`, `gameId` |
| **Competitive & Events** | `/arena`, `/arena/{arenaId}`, `/arenas/{userId}`, `/pvp`, `/lobby/*code*`, `/events`, `/event/{eventNum}`, `/championship`, `/irl/*royaleId*/{champId}`, `/online/*royaleId*/{champId}` | `arenaId`, `code`, `eventNum`, `royaleId`, `champId` |
| **Economy & Payments** | `/economy`, `/marketplace/{userId}`, `/trade/{tradeId}`, `/exchanges/{userId}`, `/exchange/{exchangeId}/edit`, `/equipment`, `/item/*itemFullString*`, `/shop`, `/premium`, `/wallet`, `/invoice/*hash*`, `/withdrawal/*hash*` | `userId`, `tradeId`, `exchangeId`, `itemFullString`, `hash` |
| **Account & Auth** | `/account`, `/account/change-password`, `/logout`, `/password-reset/*hash*`, `/sessions`, `/settings`, `/auth-required` | `hash` |
| **Chat & Help** | `/chat`, `/chat/unread`, `/chat-history/{userId}`, `/help/*page*` | `userId`, `page` |
| **Admin / Moderation (Client-defined)** | `/admin/{userId}`, `/royale-admin`, `/ipdata/*ip*`, `/device/*deviceId*`, `/anti-cheat-log/{userId}/{logId}`, `/market-log/{userId}`, `/duplicates/{userId}` | `userId`, `ip`, `deviceId`, `logId` |

Full list of all 204 patterns: [routers/routes.json](../../protocol/routers/routes.json).
