# BARA TERMINAL FULL

BARA Terminal uses three parts:

1. `frontend/` — static browser UI; deploy this folder to Vercel.
2. `relay/` — persistent Node.js HTTP + WebSocket relay; deploy to a host that supports long-running WebSocket servers.
3. `termux-agent/` — runs on the Android phone in Termux and exposes local PTY sessions only through an authenticated outbound WebSocket connection.

**Important:** Vercel static hosting does not run a persistent PTY or a permanent WebSocket relay. The relay must run separately. Do not expose a raw shell port to the public internet.

## 1. Deploy the relay

On a persistent Node.js host that supports WebSockets:

- Set the project/root directory to `relay/` (or deploy the root and use `npm --prefix relay install`).
- Run `npm install`
- Run `npm start`
- Set `BARA_ORIGIN` to the exact deployed frontend origin, for example `https://your-project.vercel.app`.
- The host must provide HTTPS/WSS. Use the public HTTPS URL as the relay URL.

The relay currently stores pairing state in memory. Restarting the relay invalidates active pairings. Use a persistent database before production/multi-user use.

## 2. Deploy the frontend to Vercel

Import the repository in Vercel and set **Root Directory** to `frontend`. Framework preset: Other. Build command: leave empty. Output directory: `.`.

After deployment, open the site, press **Settings**, and enter the relay HTTPS URL. It is saved in this browser only. Example: `https://your-relay-host.example`.

## 3. Run the Termux agent

On Android/Termux:

```sh
pkg update
pkg install python
python -m pip install -r requirements.txt
python termux_agent.py wss://YOUR-RELAY-HOST
```

Keep Termux running while using the browser. The agent prints a six-digit pairing code. Enter that code in the Vercel page.

For a local relay on the same phone, use `ws://127.0.0.1:8787` as the relay URL and run `python server.py` in `relay/`. Local HTTP/WebSocket is only for local testing.

## Features

- Responsive desktop/mobile terminal UI
- xterm.js terminal rendering
- Pairing code with short expiry
- Random browser session token
- Authenticated outbound agent WebSocket
- PTY shell sessions with create/attach/close/list
- Terminal resize and common mobile keys
- Reconnect handling and connection status

## Security notes

- The agent listens for no public inbound shell port; it connects outbound to the relay.
- Pairing codes expire after five minutes and are single-use.
- The relay uses an origin allowlist when `BARA_ORIGIN` is configured.
- Pairing and session state are in memory in this starter. Do not treat it as production-grade multi-user infrastructure until persistent storage, rate limiting, audit logs, and stronger account-level access controls are added.
- Never put relay secrets in frontend source code.
