# MedCore AI — UI Design Preview

High-fidelity design prototype for **MedCore AI**, the hospital orchestration agent.

Inspired by modern assistant layouts (slim icon rail, glass panels, chat-first composer, connector cards) with a hospital-grade teal / ink / pearl visual system — not purple AI clichés.

## Design

Locked light/dark UI system: see `DESIGN.md` in this folder.

## Run with backends

1. Start Ticketing on `:8001`
2. Start Gateway on `:8000`
3. `npm run dev` → http://127.0.0.1:5173

Vite proxies `/api` and `/health` to the gateway.
