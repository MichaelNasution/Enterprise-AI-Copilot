# DESIGN.md: Toba Copilot Design Direction

## Design Read

> Reading this as: an **editorial travel & regulation chat assistant** for **domestic and international Lake Toba visitors (with an inspectable transparency layer for evaluators)**, in a **calm Warm Alabaster & Forest Lake (`#2F5E5B`)** visual language, dial **ENERGY 2 / RHYTHM 1 / MOTION 1**.

Dial: ENERGY 2 / RHYTHM 1 / MOTION 1

| Dial | Value | Purpose (R-31) |
|---|---|---|
| **ENERGY** | 2 | Travel planning should feel warm and welcoming while remaining a calm decision tool. |
| **RHYTHM** | 1 | A chat-first workspace relies on predictable spatial rhythm so reading stays effortless. |
| **MOTION** | 1 | Hover/focus feedback and genuine progress indicators (streaming tokens, active tool steps) only; no decorative loops. |

## Color System (60-30-10 + Single Brand Accent)

- **60% Dominant Neutral Canvas**: Warm Alabaster (`#F7F5F0` Light) / Deep Olive Charcoal (`#191A18` Dark) to reduce glare during long reading.
- **30% Structural Surfaces & Bubbles**: Soft Linen (`#EFECE6` Light) / Secondary Charcoal (`#2A2C29` Dark) for user chat bubbles, left sidebar, and secondary cards; Crisp Elevated White (`#FFFFFF` Light) / Elevated Surface (`#212320` Dark) for assistant cards, composer, and right inspector panel.
- **10% Single Deliberate Accent**: Forest Lake (`#2F5E5B` Light, hover `#244A48`, container `#E6EEEC` with `#224745` text) / Calm Sage Teal (`#6CA39E` Dark with `#131B1A` ink, hover `#7FB5B0`, container `#21302E` with `#9EC8C4` text), reserved for primary actions (`Kirim`, `Setujui & Jalankan`), keyboard focus rings, active states, route waypoint banners, and inline citation chips. No bright neon cyan is used in dark mode.
- **Semantic Alert Only**: Muted Terracotta (`#9E473D` Light, container `#F7ECEA` / `#D4847A` Dark, container `#2E201E`) is strictly reserved for errors, citation warnings, offline/guardrail states, and UMKM highlights in visualizations. Never used on everyday action buttons or ambient badges.
- **Theme Toggle (R-21 / R-34)**: A working Light/Dark toggle (`#btn-theme-toggle`) in the sticky top header switches seamlessly between both modes with full contrast verification.

### Verified WCAG 2.1/2.2 AA Token Matrix

| Token | Role | Light | Dark | Target / Measured Contrast |
|---|---|---|---|---|
| `--toba-canvas` | Main viewport & top bar background | `#F7F5F0` | `#191A18` | 60% base |
| `--toba-surface` | Assistant cards, composer, right panel | `#FFFFFF` | `#212320` | 30% elevated container |
| `--toba-surface-alt` | User bubble, left sidebar, secondary cards | `#EFECE6` | `#2A2C29` | 30% secondary container |
| `--toba-border-subtle` | Hairline dividers & card borders | `#E2DFD5` | `#343632` | Structural hairline |
| `--toba-border-control` | Inputs, buttons, interactive borders | `#858279` | `#787A73` | `3.53:1–3.84:1` (L) / `3.64:1–4.02:1` (D) UI AA |
| `--toba-text` | Primary body text & headings | `#232422` | `#EAE8E2` | `13.22:1–15.59:1` (L) / `11.50:1–14.26:1` (D) AAA |
| `--toba-muted` | Secondary metadata & labels | `#5E5D58` | `#A5A39B` | `5.60:1–6.60:1` (L) / `5.58:1–6.27:1` (D) AAA |
| `--toba-accent` | Single primary interactive accent | `#2F5E5B` | `#6CA39E` | `7.31:1` (L) / `5.56:1` on surface (D) AA/AAA |
| `--toba-accent-hover` | Primary CTA hover | `#244A48` | `#7FB5B0` | High-contrast hover state |
| `--toba-accent-ink` | Text inside filled `--toba-accent` | `#FFFFFF` | `#131B1A` | `7.31:1` (L) / `6.15:1` (D) AA/AAA |
| `--toba-accent-tint` | Accent container tint (pills, cite chips) | `#E6EEEC` | `#21302E` | Container fill |
| `--toba-accent-tint-text` | Text on accent container tint | `#224745` | `#9EC8C4` | `8.66:1` (L) / `7.54:1` (D) AAA |
| `--toba-alert` | Error, offline, warning text/border | `#9E473D` | `#D4847A` | `6.14:1` (L) / `5.57:1` (D) AA |
| `--toba-alert-tint` | Alert container background | `#F7ECEA` | `#2E201E` | Paired with `--toba-alert` (`5.30:1` L / `5.50:1` D) |

## Typography, Radius, Elevation & Motif

- **Typography**: `OpenAI Sans` (weights 400, 500, 600 via `@font-face`; `16px` base body, `26px` / `1.625` line-height for chat prose) with `Source Sans 3` and system-ui fallback, paired with `IBM Plex Mono` (weights 400, 500; restricted to citation IDs and telemetry values with `tabular-nums`).
- **Radius**: Controlled radius hierarchy: `6px` (`sm`) for buttons, chips, and inline citation badges; `10px` (`md`) for starter cards, source cards, and accordions; `12px` (`lg`) for sticky composer and HITL card; `14px` (`xl`) for user/assistant chat containers; `9999px` (`full`) for the status pill only.
- **Elevation**: Flat surface hierarchy separated by hairline borders (`#E2DFD5` / `#343632`); subtle shadow only on the floating sticky composer and HITL Confirmation Card when interrupting the flow.
- **Identity Motif**: Editorial route waypoint chain (`Parapat · Tomok · Pangururan · Bukit Holbung`) with midpoint dots, echoed consistently across route answers, HITL cards, and the map summary.
- **Copywriting Rules (R-02, R-04, R-16)**: No em dashes (`—`), no decorative emoji, no marketing buzzwords, and no internal milestone codes (`M1`-`M5`) on the primary tourist-facing chat surface.
