# MedCore AI Design System (Locked)

Visual source of truth for the MedCore AI product shell. Screens: **Home**, **Chat**, **Systems**.

## Brand

- Product name: **MedCore AI** (hero-level, not nav-only)
- Personality: hospital-grade orchestration agent — calm, precise, expensive
- Avoid: purple AI clichés, Inter/Roboto/Arial stacks, flat single-color backgrounds

## Typography

| Role | Family | Use |
|------|--------|-----|
| Display | **Sora** | Titles, greeting headlines |
| UI | **Outfit** | Body, controls, chat |

## Color tokens

Defined in [`src/style.css`](src/style.css) via `data-theme="light|dark"`.

### Light

- Ink / text: `#071412` / `#10201d`
- Teal accent: `#0f766e` → `#14b8a6` → `#5eead4`
- Glass: white translucent panels over soft teal/mist atmosphere
- CTA / pills: deep ink `#0b1f1c`

### Dark

- Surface: near-black `#050a09` with teal glow atmosphere
- Text: `#e8f6f1`
- Teal accent brighter: `#2dd4bf` / `#5eead4`
- Glass: dark translucent panels with soft teal borders

## Layout language

1. **Slim icon rail** — dark ink vertical nav (logo, home, search, systems, history, theme, avatar)
2. **Glass stage** — rounded main panel (`border-radius: 32px`)
3. **Composer** — stadium-shaped input with + / mic / send
4. **Connector cards** — independent systems (Ticketing / HMS / Knowledge)
5. **Chat** — user ink bubbles (right), assistant glass bubbles (left) + source meta + action chips
6. **Systems panel** — connector registry + history

## Motion

- Staggered card entrance (spring)
- View transitions via `AnimatePresence`
- Composer / message fade-up
- Theme toggle persists in `localStorage` (`medcore-ai-theme`)

## Do not change without product review

- Token names and light/dark pairing
- Rail + glass stage composition
- Sora / Outfit pairing
- Teal/ink hospital direction (not purple)
