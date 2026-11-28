Two independent native backends: Ubuntu runs API + PostgreSQL + worker under systemd; Windows runs API + PostgreSQL + worker with Cloudflare Tunnel. Both use a Cloudflare Pages dashboard on PC/mobile. No Docker needed on user machines.

Read HUONG_DAN_2_BAN_VPS_WINDOWS.md in the repository or archive. Windows requires Python 3.12 and PostgreSQL 16 installed first. Cloudflare domains/Pages/Tunnel must be configured in the user's account.

Packages are gated by Windows and Ubuntu tests with real PostgreSQL, native API, empty worker registration, secure cookies, CSRF and WebSocket. Tests do not send Telegram messages. Full setup on a user's machine and live Cloudflare routing still require deployment verification.
