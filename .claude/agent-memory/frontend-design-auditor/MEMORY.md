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

## Button Shape System (NOT coherent — established finding)

- `.btn` base: `border-radius: 14px`
- `.btn-outline` duplicate: `border-radius: 14px` (explicit, redundant)
- `.quick-btn`: `border-radius: 10px`
- `.lg-btn` (liquid glass): `border-radius: 50px` (pill — completely different language)
- `.sidebar-new-project-confirm/cancel`: `border-radius: 6px`
- `.sidebar-add-btn`: `border-radius: 6px`
- `.project-close-btn`: `border-radius: 50%` (circle)
- `.dock-popup-btn`: `border-radius: 8px`
- `.tab-btn`: `border-radius: 10px`
- **Total distinct button radii: 7 different values across action buttons — no coherent system**

## Terra Sidebar Design Anomaly (Established)

- `promax-sidebar.css` introduces `--terra-*` variables (warm beige palette: `#eeece2`, `#bd5d3a`)
- `body .sidebar` AND `body.dark-mode .sidebar` share the SAME Terra beige gradient in promax-sidebar.css
- `styles.css` overrides `body.dark-mode .sidebar` with `background: #2b2620 !important` — dark warm brown
- Result: Dark mode sidebar is dark brown (#2b2620) with the same warm-tone components as light mode — sidebar is the only component with a true "dark" variant; the rest of the UI (modals, notifications) stay light-mode themed

## Dark Mode Coverage Gaps (Established)

- `.notification` (toast): uses `--bg-secondary` and `--border-primary` which are light-mode tokens. **No dark override exists.**
- `.context-menu`: uses `--bg-secondary` (light). **No dark override.**
- `.segment-tooltip`: uses `--bg-primary` (light). **No dark override.**
- `.stats-result-card`: `background: white` — **No dark override.**
- `.move-to-project-dropdown`: `background: white` — dark override exists in styles.css line 2942
- Loading overlay: hardcoded `background: rgba(15, 23, 42, 0.95)` but `.loading-text` uses `--text-secondary` (light mode value in dark mode context)
- `unitConfirmSection` (layerSelectModal): inline `background: #fef3c7; color: #92400e; color: #78350f` — **zero dark mode support**, completely baked in light mode

## Hardcoded Color Violations in HTML (Modals)

- `layerSelectModal` header div: `background: #f9f9f7; color: #999; border: 1px solid #eee` (line 937)
- `layerSelectList` wrapper: `border: 1px solid #eee` (line 944)
- `layerCalcSettingsModal` table header: `background: #f7f7f5` (line 1108)
- These elements have no dark mode override and will appear as white/light elements inside the dark-themed modal container

## Critical `transition: all` Count

- `styles.css`: 22 instances of `transition: all`
- `promax-sidebar.css`: 11 instances of `transition: all`
- Total: 33 instances — performance risk (animates layout properties, width, opacity, padding all at once)

## Border-Radius Fragmentation Count

- Unique values in CSS files (excluding CSS vars): 10px(20), 8px(15), 6px(10), 50%(10), 12px(8), 2px(7), 14px(5), 16px(3), 4px(3), 24px(2), 22px(2), 9px(2), 999px(1), 7px(1), 5px(1), 20px(1)
- 16 distinct numeric radius values — far exceeds the 5-token scale defined in :root

## `!important` Overuse (Established)

- Dark mode overrides in `styles.css` lines 2970-3318 use `!important` on virtually every property
- This is a debt indicator: the cascade was broken (specificity conflicts) requiring forced overrides
- Count: approximately 80+ `!important` declarations in the dark mode section alone

## UX / Intuitiveness Issues (Established)

- Canvas default mode is dark (black), sidebar is Terra beige — two entirely different aesthetic systems on screen simultaneously with no visual bridge
- `body.dark-mode` dark mode toggle exists in DOM as `<input id="darkModeSwitch" checked>` but is `display:none` (moved to dock) — creates confusion about which control is canonical
- `project-detail-placeholder`: English text FIXED to "選擇一筆紀錄以檢視詳情" (P2 #13)
- Several modal titles use emoji (`📋`, `📊`, `📐`, `🏷️`) which are inconsistent with the otherwise clean glass-morphism design language
- The dock auto-hides via `dock-trigger` hover zone — this is a discovery problem; users don't know the dock exists

## Font System (FIXED — P2 #11 resolved)

- `--font-sans: "Segoe UI", "Microsoft JhengHei", sans-serif` — the canonical token in `:root`
- `.lg-modal`, `.lg-modal-title`, `.lg-modal-input`, `.lg-btn` in `index.html` now use `var(--font-sans)` (was hardcoded `'微軟正黑體'`)
- `"Lora"` remains intentionally in `promax-sidebar.css`: `.sidebar` (line 1249) and `.mini-popup` (line 1941) — both are Terra sidebar cluster components, intentional serif display choice
- `#projectDetailModal .project-detail-window` in `promax-sidebar.css` changed from `"Lora"` to `var(--font-sans)` — data-records modal should use system font
- **Result: 2 active font families — `--font-sans` (all UI) and `"Lora"` (Terra sidebar only)**

## Modal Close Behavior (FIXED — P2 #12 resolved)

- ESC: handled globally by `handleKeyDown` (line 7481) for all `.modal-overlay.show` and `.project-detail-overlay.show`
- Backdrop click: was ONLY on `#projectNameModal` (via `onclick="handleProjectNameOverlayClick(event)"`). Fixed by adding a delegated `document.addEventListener("click", ...)` at line 3239 that handles all `.modal-overlay.show` elements generically.
- `#projectNameModal` uses `is-open` class (not `show`) and has its own handler — explicitly excluded from the generic backdrop handler.
- All 7 standard modals now support: ESC + backdrop click + explicit close button.

## English/Chinese Text (FIXED — P2 #13 resolved)

- `#projectDetailTitle` h2 initial content changed from `"Project Name"` to empty string (JS populates it)
- `.project-detail-placeholder` text changed from `"Select a record to view details"` to `"選擇一筆紀錄以檢視詳情"`
- `statsNameModal` "Project" label changed to `"儲存至專案"`
- Remaining English in source: HTML comments (`<!-- Project records list -->`), JS variable names — NOT user-facing, do not re-flag

## For Future Audits: Do NOT Re-Flag

- The Terra warm-beige sidebar color is an intentional design choice, not an error
- The dark canvas + light sidebar coexistence is architectural (sidebar overlays canvas)
- `display:none` hidden elements in sidebar content are intentional JS compatibility stubs
- `state.darkMode = true` as default is intentional (dark canvas is primary use context)
- `"Lora"` font on `.sidebar` and `.mini-popup` is intentional (Terra design language)
- `"Lora"` on `#projectDetailModal` was removed (P2 #11 fix) — do not re-add
