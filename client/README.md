# ChessMetrics client

React 19 + Vite 7 + Tailwind 4. Routing with `react-router-dom` v7, data fetching with
`@tanstack/react-query` v5, boards with `react-chessboard` v5 (MIT) and move legality with
`chess.js` (BSD-2). The API it talks to is documented in `../backend/CONTRACTS.md`.

## Running

```sh
npm install
cp .env.example .env.local   # then edit
npm run dev                  # http://localhost:5173
```

### Environment

| Variable | Default | Meaning |
|---|---|---|
| `VITE_API_URL` | `""` (same origin) | Base URL of the Flask API. Trailing slashes are ignored. |
| `VITE_DEV_LOGIN` | `0` | `1` shows a "Dev login" button on `/connect` (the backend must run with `DEV_LOGIN=1`). |
| `VITE_MOCK` | `0` | `1` serves fixture JSON from `src/api/mock/` instead of calling the API. |
| `API_PROXY_TARGET` | `http://localhost:5000` | Where the dev server proxies `/api` (not exposed to the browser). |

### Talking to Flask in development: two options

1. **Dev proxy (recommended).** Leave `VITE_API_URL` empty (`VITE_API_URL=`). `vite.config.js`
   proxies `/api/*` to `http://localhost:5000`, so the session cookie is same-origin and no
   CORS is involved. The Lichess login link (`/api/auth/lichess/login`) also goes through the
   proxy.
2. **Direct, cross-origin.** Set `VITE_API_URL=http://localhost:5000`. Every request uses
   `credentials: "include"`; Flask's CORS config must allow `FRONTEND_ORIGIN`
   (default `http://localhost:5173`) with credentials.

For production, serve the built `dist/` behind the same origin as the API, or set
`VITE_API_URL` at build time.

### Mock mode (no backend)

```sh
VITE_MOCK=1 npm run dev        # or: VITE_MOCK=1 npm run build && npm run preview
```

You are logged in as `demo_player` with two linked players. The fixtures include a fully
analysed 44-move game (open any game in `/games`). The moves are real; the evaluations are
hand-scripted. You also get stats for every page, practice cards with stepwise solutions, and
a sync banner that counts down. The mock module is loaded with a dynamic `import()` behind
`import.meta.env.VITE_MOCK === '1'`, so normal builds don't include it.

## Layout

```
src/api/client.js     fetch wrapper (base URL, credentials, ApiError{status}, 401 -> /connect)
src/api/hooks.js      React Query hooks, one per endpoint
src/api/mock/         dev-only fixtures (VITE_MOCK=1)
src/adapters/         one adapter per stats page: maps the API JSON to the view model
src/pages/            route components
src/components/       layout, chess (Board, EvalGraph, MoveList), charts, ui
src/lib/              Win%, formatting, labels, chess helpers, localStorage helpers
```

The stats endpoints' sub-shapes are owned by `backend/stats`. Each page reads them only
through its adapter in `src/adapters/`, whose doc comment lists the shape it assumes. To align
with the backend, change the adapter and nothing else.

## Scripts

- `npm run dev`: dev server with the `/api` proxy
- `npm run build`: production build to `dist/`
- `npm run lint`: ESLint
- `npm run preview`: serve `dist/`
