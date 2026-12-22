# Timeline Theme Previews

The generated static HTML gallery (`site/index.html` and `site/history/<album-id>/<run-id>.html`) includes four built-in themes powered by **100% offline, zero-dependency inline CSS** (no external stylesheets, web fonts, or CDN requests; enforced by `Content-Security-Policy: default-src 'none'`).

Use the **Theme** dropdown in the top-right corner of the timeline to switch at any time:

- **Auto (System)** *(default)* — Automatically follows your OS Light or Dark appearance (`prefers-color-scheme`) and updates live when your Mac switches appearance.
- **☀ Light** — Apple frosted glass with silver/electric-blue accents.
- **☾ Dark** — Obsidian frosted glass with sky-blue and indigo accents.
- **⚡ Cyberpunk 2077** — Night City HUD with chamfered corners, tactical micro-grid, scanline overlay, and Cyber Yellow / Kiroshi Cyan / Crimson accents.
- **⟁ Evangelion** — NERV / MAGI & EVA Unit-01 console with diagonal hazard stripes, serif `NERV //` header, violet-obsidian armor panels, neon acid green, and MAGI amber accents.

> **Note:** All previews below use synthetic placeholder artwork and fictional text. No real photos, people, comments, or reactions are shown.

---

## ☀ Light (Apple Frosted Glass)

Clean Apple-native frosted glass with subtle blue/cyan ambient glow, crisp hairline borders, single-line cascading multi-select filters, and a floating bottom navigation dock.

![Light theme timeline preview](sample-timeline.svg)

| Role | Color |
| --- | --- |
| Background | `#eef2f8` |
| Accent | `#0071e3` |
| Secondary glow | `#06b6d4` |

---

## ☾ Dark (Apple Pro Obsidian)

Deep obsidian canvas with luminous sky-blue and indigo frosted glass surfaces designed to make photos and videos pop in low light.

![Dark theme timeline preview](theme-dark.svg)

| Role | Color |
| --- | --- |
| Background | `#070a12` |
| Accent | `#38bdf8` |
| Secondary glow | `#818cf8` |

---

## ⚡ Cyberpunk 2077 (Night City HUD)

Tactical Night City interface with chamfered polygon cuts, subtle cyan wireframe grid and CRT scanlines, monospace HUD typography, and bold Cyber Yellow primary actions.

![Cyberpunk 2077 theme timeline preview](theme-cyberpunk.svg)

| Role | Color |
| --- | --- |
| Background | `#05060b` |
| Primary HUD (Cyber Yellow) | `#fcee0a` |
| Data / Telemetry (Kiroshi Cyan) | `#00f0ff` |
| Alert / Active (Night City Crimson) | `#ff003c` |

---

## ⟁ Evangelion (EVA-01 / NERV MAGI)

Inspired by EVA Unit-01 and NERV's MAGI command terminals: deep armored violet surfaces, diagonal orange/black caution stripe, bold serif `NERV //` header, acid-green accents, and MAGI amber telemetry.

![Evangelion theme timeline preview](theme-eva.svg)

| Role | Color |
| --- | --- |
| Background | `#080410` |
| Primary (EVA-01 Acid Green) | `#62ff2e` |
| Tactical (MAGI Amber) | `#ff6a00` |
| Armor Trim (EVA-01 Violet) | `#9d4edd` |
| Hazard / Alert | `#ff1e27` |

---

Back to [README](../README.md) · See also [Architecture & Technical Documentation](ARCHITECTURE.md)
