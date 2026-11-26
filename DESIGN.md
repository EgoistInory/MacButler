# MacButler Design System (`DESIGN.md`)

> Aesthetic Direction: **Cupertino Precision Telemetry × Linear Hairline Craft**
> Reference DNA: Raycast / Linear dark console hairlines, Apple macOS System Settings Storage segmented bar, CleanMyMac / DaisyDisk spatial clarity.

## 1. Color System (90/10 Rule + Dual Theme)

### Dark Theme — Obsidian Telemetry (Default)
- `--bg-canvas`: `#0b0f17` (primary viewport backdrop with subtle top-right radial ambient `#132231`)
- `--bg-sidebar`: `#0f1520` (frosted `232px` left rail)
- `--bg-surface`: `#131b28` (panels, unified lists)
- `--bg-surface-elevated`: `#182232` (inputs, modals, drawers, hover surface)
- `--bg-surface-subtle`: `rgba(255, 255, 255, 0.025)` (nested expanded rows)
- `--border-hairline`: `rgba(148, 163, 184, 0.14)` (`1px` structural dividers replacing heavy drop shadows)
- `--border-strong`: `rgba(148, 163, 184, 0.26)` (active inputs, dialogs)
- `--text-primary`: `#eef2f8`
- `--text-secondary`: `#99a7bd`
- `--text-muted`: `#6d7d96`
- `--accent`: `#5ee4b2` (Primary Mint — used strictly for active indicators, KPI focal value, primary CTA, focus rings)
- `--accent-ink`: `#08271f` (text on primary mint CTA)
- `--accent-soft`: `rgba(94, 228, 178, 0.09)` (focal metric tint & active nav fill)
- Semantic Status Pills (low-saturation):
  - Safe: text `#6ee7b7`, bg `rgba(16, 185, 129, 0.12)`, border `rgba(16, 185, 129, 0.24)`
  - Caution: text `#fbbf24`, bg `rgba(245, 158, 11, 0.12)`, border `rgba(245, 158, 11, 0.25)`
  - Info: text `#93c5fd`, bg `rgba(59, 130, 246, 0.11)`, border `rgba(59, 130, 246, 0.24)`
  - Danger: text `#fca5a5`, bg `rgba(239, 68, 68, 0.12)`, border `rgba(239, 68, 68, 0.26)`

### Light Theme — Cupertino Archival (`[data-theme="light"]`)
- `--bg-canvas`: `#f5f6f8`
- `--bg-sidebar`: `#eceff4`
- `--bg-surface`: `#ffffff`
- `--bg-surface-elevated`: `#f8fafc`
- `--bg-surface-subtle`: `#f3f5f8`
- `--border-hairline`: `rgba(15, 23, 42, 0.09)`
- `--border-strong`: `rgba(15, 23, 42, 0.18)`
- `--text-primary`: `#0f172a`
- `--text-secondary`: `#475569`
- `--text-muted`: `#64748b`
- `--accent`: `#0d8a65`
- `--accent-ink`: `#ffffff`
- `--accent-soft`: `rgba(13, 138, 101, 0.09)`

Both themes set explicit `color-scheme: dark` / `color-scheme: light` so native scrollbars, checkboxes, and dialogs match cleanly.

## 2. Typography & Numeric Discipline
- **UI Sans**: `-apple-system, BlinkMacSystemFont, "SF Pro Display", "PingFang SC", "Hiragino Sans GB", sans-serif`
- **Editorial KPI Numerals**: `"New York", "SF Pro Display", Georgia, "Songti SC", serif` for large hero percentages / capacity callouts, paired with `tabular-nums`
- **Monospace**: `"SF Mono", ui-monospace, SFMono-Regular, Menlo, monospace` for paths, BundleIDs, Brew tokens, and byte counters
- **Scale**:
  - View Title (`h1`): `28px`, weight `650`, tracking `-0.025em`
  - Hero KPI (`summary-amount` / `kpi-value`): `40px`, weight `700`, tracking `-0.03em`, `font-variant-numeric: tabular-nums`
  - Section Title (`h2`): `18px`, weight `600`
  - Row Title: `14.5px`, weight `550`
  - Metadata / Path: `12px`, `overflow-wrap: anywhere` with `title` tooltip for full paths
  - Badges / Buttons / Nav / Tabs: strict `white-space: nowrap`

## 3. Layout Rhythm & Spatial Structure
- **8px Base Grid**: Sidebar `232px` fixed on desktop (`>= 761px`), horizontal scrollable top rail on mobile (`<= 760px`).
- **Top Context Bar / Gutter**: `28px–36px` canvas padding, max content width `1480px`.
- **Unified 1px-Divided KPI Ribbon**: Replaces disconnected floating boxes with a single continuous horizontal strip separated by `1px` hairlines, highlighting the primary actionable figure with `--accent-soft`.
- **Segmented Storage Telemetry Bar**: Color-coded proportional bar visualizing macOS capacity across Apps, Dev Workspaces & Build Artifacts, AI Agents & Runtimes, Library/Caches, and Available Space.

## 4. Flagship Interaction Containers
- **Command Palette (`⌘K` / `Ctrl+K`)**: Instant view switching, trigger rescan, toggle theme, open Full Disk Access settings.
- **Slide-Over Detail Drawer (`540px` desktop, `100%` mobile)**: App Uninstaller associations and Space Insight path inspection without losing list scroll context.
- **Dry-Run Preview Modal**: Explicit dry-run verification, rejected-path diagnostics, and mandatory confirmation checkbox before `send2trash`.

## 5. Motion Discipline (`<= 320ms`)
- View transition: `220ms cubic-bezier(0.22, 0.61, 0.36, 1)` subtle `6px` vertical settle.
- Drawer entry: `280ms cubic-bezier(0.22, 1, 0.36, 1)` slide-in.
- Interactive controls: `150ms ease` border & background transitions.
- Full compliance with `@media (prefers-reduced-motion: reduce)`.
