# AGENTS.md — MediDrishti AI Project Rules

## 1. App-First (Phone / Android), Not Web-First
- **Target platform:** Build end-to-end for a **mobile phone / Android app** using Flet (`frontend/`), designed around portrait phone screens, touch targets, and mobile workflows.
- `flet run --web` is only for local previewing. Never design desktop-only or web-first layouts.

## 2. Strict User Permission Before Adding Anything
- **Ask the user for permission first** before introducing any color, font size, text copy, icon, button, card, extra screen, or UI element not explicitly requested.
- Follow strict adherence: build only what was instructed—nothing more, nothing less.

## 3. End-to-End Theme Tokens (`frontend/theme.py`)
- **`frontend/theme.py` is the single source of truth** for all colors, spacing, corner radii, typography sizes, and page-level theming (`THEME`, `ThemeTokens`, `apply_app_theme`).
- **White light mode only (for now):** The app supports **white light mode only** (`bg="#FFFFFF"`, `ft.ThemeMode.LIGHT`). Do not add dark mode, `#000000`/`#121212` backgrounds, or theme toggles unless explicitly requested by the user.
- **No hardcoded styles:** Never hardcode hex colors, font sizes, radii, or spacing inside `frontend/screens/` or `frontend/components/`. Always reference `THEME` (or passed `tokens: ThemeTokens`).
- **Web bootstrap sync:** `frontend/assets/index.html` and `frontend/assets/manifest.json` must be generated from `THEME` via `sync_web_assets(THEME)` in `frontend/theme.py` (also invoked automatically in `frontend/main.py` on startup). Do not hardcode disconnected theme colors in those files.

## 4. Branding & Assets
- Always use `frontend/assets/icon.png` (transparent RGBA MediDrishti AI logo) and its derived icons (`frontend/assets/favicon.png`, `frontend/assets/icons/*.png`).
- Never leave default Flet icons, titles, or loading colors (`#121212`, `#FF005F`, `"Flet"`) visible anywhere.

## 5. Project Structure
- `frontend/` — Flet mobile client (`main.py`, `theme.py`, `screens/`, `components/`, `services/`, `assets/`)
- `backend/` — FastAPI backend (`main.py`, `routes/`, `database/`, `services/`)
- `ai_models/` — Model artifacts (`ocr/`, `detection/`, `embeddings/`)
- `datasets/` — Training/evaluation datasets
- `tests/` — Test suite
- `pyproject.toml` — Flet (`[tool.flet.app] path = "frontend"`, `icon_background = "#ffffff"`) and pytest config
