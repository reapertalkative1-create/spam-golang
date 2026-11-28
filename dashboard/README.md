# DEVYN dashboard — Cloudflare Pages

Source code for the dashboard only. The API and PostgreSQL run on an Ubuntu VPS; Telegram workers run on Windows or Linux.

Cloudflare Pages Git integration:

- Repository root directory: `dashboard`
- Production branch: `main`
- Build: `npm run build`
- Output: `dist`
- Build environment: `NODE_VERSION=22`
- Production runtime variable: `API_ORIGIN=https://YOUR_API_HOST` (origin only, no `/api`)

Redeploy after changing runtime variables. `public/_worker.js` provides a same-origin API/WebSocket proxy; `public/_routes.json` routes only `/api/*` and `/health/*` through it. Native Pages SPA fallback handles client routes; do not add a `404.html` file. Keep credentials, session files and database backups out of this folder.

Full Vietnamese guide:
[HUONG_DAN_VPS_WINDOWS_CLOUDFLARE.md](https://github.com/reapertalkative1-create/spam-golang/blob/main/HUONG_DAN_VPS_WINDOWS_CLOUDFLARE.md)

Local development: `npm ci`, `npm run dev` (API on localhost:8000). Checks: `npm test -- --maxWorkers=2 --minWorkers=1`, `npm run build`.
