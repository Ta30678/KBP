# Frontend Design Auditor — Persistent Memory
# Project: Wall Quantity Calculator (牆量計算工具)

## Key Architecture Facts

- SPA files: `static/index.html` (~10,719 lines), `static/styles.css` (3,318 lines), `static/promax-sidebar.css` (2,373 lines)
- Default body class: `<body class="dark-mode">` — dark mode is the DEFAULT state
- `state.darkMode = true` at JS initialization
- Dark mode toggle: `body.classList.toggle("dark-mode", state.darkMode)` — class-based

## Design System Tokens (Confirmed)

- **CSS variables declared in `:root`**: `--space-1` (4px) through `--space-12` (48px) — an 8px-base scale exists
- **Border-radius tokens**: `--radius-sm` (4px), `--radius-md` (8px), `--radius-lg` (12px), `--radius-xl` (16px), `--radius-full` (9999px); plus Apple-specific `--apple-radius-sm/md/lg/xl` (8/12/16/20px)
- **Typography scale**: xs=12px, sm=13px, base=14px, lg=16px, xl=18px, 2xl=24px, 3xl=30px
- **Transitions**: `--transition-fast` (150ms), `--transition-normal` (200ms), `--transition-slow` (300ms), `--transition-spring` (300ms spring)
- **Apple spring transitions**: `--apple-spring` (500ms), `--apple-spring-fast` (350ms), `--apple-ease` (300ms)
- **Dark mode tokens** (redefined in `body.dark-mode`): `--bg-primary: #1e1a16`, `--bg-secondary: #2b2620`, `--bg-tertiary: #3d342e`, `--text-primary: #e4e4e7`, `--border-primary: rgba(228,228,231,0.1)`

## Button Shape System (NOT coherent — established finding)

- `.btn` base: `border-radius: 14px`
- `.btn-outline` duplicate: `border-radius: 14px` (explicit, redundant)
- `.quick-btn`: `border-radius: 10px`
- `.lg-btn` (liquid glass): `border-radius: 50px` (pill)
- `.sidebar-new-project-confirm/cancel`: `border-radius: 6px`
- `.sidebar-add-btn`: `border-radius: 6px`
- `.project-close-btn`: `border-radius: 50%` (circle)
- `.dock-popup-btn`: `border-radius: 8px`
- `.tab-btn`: `border-radius: 10px`
- **Total distinct button radii: 7 different values — no coherent system**

## Terra Sidebar Design Anomaly (Established)

- `promax-sidebar.css` introduces `--terra-*` variables (warm beige palette: `#eeece2`, `#bd5d3a`)
- Dark mode sidebar is dark brown (#2b2620) via `styles.css` `!important` override
- Terra sidebar is an intentional design choice — do not re-flag

## Dark Mode Coverage Gaps (Established)

- `.notification` (toast): no dark override
- `.context-menu`: no dark override
- `.segment-tooltip`: no dark override
- `.stats-result-card`: `background: white` — no dark override
- `unitConfirmSection`: inline colors `#fef3c7; #92400e; #78350f` — no dark override
- `.type-category-header` (assignTypeModal): uses `var(--bg-secondary)` = same as `.modal` bg in dark mode → contrast collapse

## Hardcoded Color Violations in HTML (Modals)

- `layerSelectModal` header: `background: #f9f9f7; color: #999; border: 1px solid #eee` (line 937)
- `layerSelectList` wrapper: `border: 1px solid #eee` (line 944)
- `layerCalcSettingsModal` table header: `background: #f7f7f5` (line 1108)

## Critical `transition: all` Count

- `styles.css`: 22 instances; `promax-sidebar.css`: 11 instances — 33 total
- `.btn` uses `transition: all 280ms` — should specify `background, box-shadow, transform` only

## Border-Radius Fragmentation Count

- 16 distinct numeric radius values — far exceeds the 5-token scale defined in :root

## `!important` Overuse (Established)

- ~80+ `!important` declarations in dark mode section (styles.css lines 2970-3318)

## Modal Open/Close Transform Bug (P0 — UNRESOLVED)

- `styles.css` lines 1274-1279: closed=`scale(1.235) translateY(10px)`, open=`scale(1.3) translateY(0)`
- Scale NEVER reaches 1.0 — all modals render 30% oversized in open state
- Correct values: closed=`scale(0.95) translateY(8px)`, open=`scale(1) translateY(0)`

## assignTypeModal — Critical Architecture Finding (UNRESOLVED)

- `toggleTemplate()` (index.html line 9966) calls `renderBuiltinTypesList()` → `listEl.innerHTML = html` (full DOM rebuild)
- CSS transitions cannot animate on newly created DOM nodes → template expand/collapse has NO animation
- ALL mutations (toggleInstanceSelection, deleteTypeInstance, updateInstanceThickness, updateInstanceColor) also call `renderBuiltinTypesList()` → full DOM rebuild on every click
- `updateInstanceThickness()` causes focus loss on number input (input destroyed and recreated)
- Category-level accordion (`toggleTypeCategory()`) correctly uses classList.toggle on existing DOM — works fine
- Template-level accordion uses broken innerHTML rebuild — no smooth animation at any interaction

## Animation Pattern: Class-Toggle vs innerHTML-Rebuild (Architectural Rule)

- CORRECT: `element.classList.toggle('is-expanded')` + CSS `max-height: 0 → 600px` with transition
- WRONG: `container.innerHTML = rebuildEverything()` — CSS transitions cannot animate newly created nodes
- Reference correct implementations: `toggleTypeCategory` (category level), `toggleRecentItemExpand` (sidebar)
- Fix requires: add `data-template-name` attrs to `.template-row`, use DOM querying + classList.toggle
- Also need to add CSS to `.instance-list`: `overflow: hidden; max-height: 0; transition: max-height 0.25s, opacity 0.2s;`

## `.instance-list` CSS Gap (UNRESOLVED)

- No `overflow: hidden`, no `max-height` transition, no `opacity` transition
- Collapse direction: instantaneous (no animation at all)

## UX / Intuitiveness Issues

- Several modal titles use emoji (`📋`, `📊`, `📐`, `🏷️`) — inconsistent with glass-morphism design language
- The dock auto-hides via `dock-trigger` hover zone — discovery problem

## Font System (FIXED — P2 #11 resolved)

- `--font-sans: "Segoe UI", "Microsoft JhengHei", sans-serif` — canonical token
- `"Lora"` remains intentionally on `.sidebar` and `.mini-popup` — Terra design choice
- `#projectDetailModal` switched from `"Lora"` to `var(--font-sans)` — do not re-add

## Modal Close Behavior (FIXED — P2 #12 resolved)

- All 7 standard modals now support ESC + backdrop click + explicit close button

## English/Chinese Text (FIXED — P2 #13 resolved)

- placeholder, projectDetailTitle, statsNameModal "Project" label — all fixed

## For Future Audits: Do NOT Re-Flag

- Terra warm-beige sidebar color is intentional
- Dark canvas + light sidebar coexistence is architectural
- `display:none` elements in sidebar are intentional JS stubs
- `"Lora"` font on `.sidebar` and `.mini-popup` is intentional
- English in HTML comments and JS variable names is NOT user-facing
