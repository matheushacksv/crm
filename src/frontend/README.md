# CRM frontend

Nuxt 4 SPA (`ssr: false`) with Nuxt UI v4 (Tailwind 4). UI text is in Brazilian Portuguese. Uses **bun** only.

## Development

```bash
bun install
cp .env.example .env      # optional
bun run dev               # http://localhost:3000
```

The backend must be running (`http://localhost:8000`) and allow `http://localhost:3000` through CORS.

| Variable | Default | Purpose |
|---|---|---|
| `NUXT_PUBLIC_API_BASE` | `http://localhost:8000/api` | Backend API base URL (`runtimeConfig.public.apiBase`) |

## Scripts

| Script | What it does |
|---|---|
| `bun run dev` | Dev server on :3000 |
| `bun run build` | Production build |
| `bun run preview` | Preview the production build |
| `bun run lint` | ESLint (`@nuxt/eslint`, flat config) |
| `bun run typecheck` | `nuxt typecheck` (vue-tsc) |
| `bun run test` | Vitest + `@nuxt/test-utils` |

CI (`frontend` job) runs `lint`, `typecheck`, `test` and `build`.

## Auth flow

- `POST /token/pair` returns an access token (15 min) and a refresh token (7 days). Both are kept in `SameSite=Strict` cookies (`secure` on https).
- `useApi()` (`app/utils/apiClient.ts`) adds `Authorization: Bearer <access>`. On a `401` it calls `POST /token/refresh` **once**, shared by all concurrent requests (refresh tokens rotate, so parallel refreshes would blacklist each other), stores the new pair and retries the request. If the refresh fails, the session is cleared and the user goes to `/login`.
- `app/middleware/auth.global.ts` sends anonymous users to `/login?redirect=<path>` and logged-in users away from `/login`. The redirect target is only honoured when it is a same-site path (`app/utils/redirect.ts`).
- `logout()` calls `POST /token/blacklist` and clears the cookies even if the call fails.
- `apiErrorMessage(error)` (`app/utils/apiError.ts`) turns API errors (`detail` string/array, Ninja 422, network, 429) into a message for the UI.
