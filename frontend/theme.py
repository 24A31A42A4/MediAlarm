"""End-to-end design tokens and Flet light-theme configuration for MediDrishti AI."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import flet as ft


@dataclass(frozen=True)
class ColorTokens:
    """Color palette tokens (white light mode default + brand accents)."""

    bg: str = "#FFFFFF"
    surface: str = "#F5F5F5"
    surface_alt: str = "#F8FAFC"
    border: str = "#CBD5E1"
    text_primary: str = "#0F172A"
    text_secondary: str = "#64748B"
    accent_purple: str = "#7D2CCC"
    accent_blue: str = "#0263B8"
    error: str = "#DC2626"
    success: str = "#16A34A"
    warning: str = "#D97706"
    shadow: str = "#140F172A"


@dataclass(frozen=True)
class SpacingTokens:
    """Layout and component spacing tokens (in logical px)."""

    xxs: int = 2
    xs: int = 4
    sm: int = 8
    md: int = 16
    lg: int = 24
    xl: int = 32


@dataclass(frozen=True)
class RadiusTokens:
    """Corner radius tokens."""

    sm: int = 8
    md: int = 12
    lg: int = 16
    xl: int = 24


@dataclass(frozen=True)
class SizeTokens:
    """Shared component dimension and stroke tokens (in logical px)."""

    mobile_max_width: int = 480
    form_max_width: int = 400
    button_height: int = 52
    button_secondary_height: int = 48
    cta_height: int = 120
    cta_max_width: int = 280
    cta_icon_size: int = 36
    icon_md: int = 20
    nav_icon_size: int = 24
    nav_add_button_size: int = 48
    navbar_icon_size: int = 32
    navbar_shadow_blur: int = 8
    navbar_shadow_offset_y: int = 2
    avatar_size: int = 44
    profile_avatar_size: int = 64
    header_logo_size: int = 88
    launcher_logo_size: int = 220
    preview_image_height: int = 280
    thumb_size: int = 96
    remove_badge_size: int = 24
    border_width: int = 1
    border_focus_width: int = 2
    loader_size: int = 24
    loader_stroke: int = 3


@dataclass(frozen=True)
class TypographyTokens:
    """Typography family, scale, and weight tokens."""

    font_family: str = "Inter"
    font_family_fallback: tuple[str, ...] = (
        "Roboto",
        "Noto Sans",
        "Noto Sans Devanagari",
        "Noto Sans Telugu",
    )
    h1: int = 30
    h2: int = 20
    h3: int = 16
    body: int = 16
    label: int = 14
    caption: int = 12
    weight_bold: ft.FontWeight = ft.FontWeight.BOLD
    weight_semibold: ft.FontWeight = ft.FontWeight.W_600
    weight_medium: ft.FontWeight = ft.FontWeight.W_500
    weight_regular: ft.FontWeight = ft.FontWeight.NORMAL


@dataclass(frozen=True)
class ThemeTokens:
    """Root theme token bundle shared across the entire frontend."""

    colors: ColorTokens = ColorTokens()
    spacing: SpacingTokens = SpacingTokens()
    radius: RadiusTokens = RadiusTokens()
    sizes: SizeTokens = SizeTokens()
    typography: TypographyTokens = TypographyTokens()


THEME = ThemeTokens()

DARK_COLORS = ColorTokens(
    bg="#0F172A",
    surface="#1E293B",
    surface_alt="#334155",
    border="#334155",
    text_primary="#F8FAFC",
    text_secondary="#94A3B8",
    accent_purple="#A855F7",
    accent_blue="#38BDF8",
    error="#F87171",
    success="#4ADE80",
    warning="#FBBF24",
    shadow="#40000000",
)

DARK_THEME = ThemeTokens(colors=DARK_COLORS)


def get_theme(mode: str = "light") -> ThemeTokens:
    """Return DARK_THEME for 'dark' or THEME (light) otherwise."""
    return DARK_THEME if str(mode).strip().lower() == "dark" else THEME


def text_style(
    tokens: ThemeTokens = THEME,
    *,
    size: Optional[int] = None,
    weight: Optional[ft.FontWeight] = None,
    color: Optional[str] = None,
) -> ft.TextStyle:
    """Build a TextStyle bound to the shared font family, fallbacks, and scale."""
    t = tokens.typography
    return ft.TextStyle(
        font_family=t.font_family,
        font_family_fallback=list(t.font_family_fallback),
        size=size if size is not None else t.body,
        weight=weight,
        color=color,
    )


def build_text_theme(tokens: ThemeTokens = THEME) -> ft.TextTheme:
    """Build a Material 3 TextTheme strictly from TypographyTokens and ColorTokens."""
    c = tokens.colors
    t = tokens.typography
    return ft.TextTheme(
        headline_large=text_style(tokens, size=t.h1, weight=t.weight_bold, color=c.text_primary),
        headline_medium=text_style(tokens, size=t.h2, weight=t.weight_bold, color=c.text_primary),
        title_large=text_style(tokens, size=t.h2, weight=t.weight_bold, color=c.text_primary),
        title_medium=text_style(tokens, size=t.h3, weight=t.weight_semibold, color=c.text_primary),
        body_large=text_style(tokens, size=t.body, weight=t.weight_regular, color=c.text_primary),
        body_medium=text_style(tokens, size=t.label, weight=t.weight_regular, color=c.text_primary),
        body_small=text_style(tokens, size=t.caption, weight=t.weight_regular, color=c.text_secondary),
        label_large=text_style(tokens, size=t.body, weight=t.weight_medium, color=c.text_primary),
        label_medium=text_style(tokens, size=t.label, weight=t.weight_medium, color=c.text_secondary),
        label_small=text_style(tokens, size=t.caption, weight=t.weight_regular, color=c.text_secondary),
    )


def build_flet_theme(tokens: ThemeTokens = THEME) -> ft.Theme:
    """Build a Material 3 light Flet Theme from the shared design tokens."""
    c = tokens.colors
    t = tokens.typography
    r = tokens.radius
    sz = tokens.sizes
    tt = build_text_theme(tokens)
    btn_text_style = text_style(tokens, size=t.body, weight=t.weight_medium)
    btn_shape = ft.RoundedRectangleBorder(radius=r.md)

    return ft.Theme(
        use_material3=True,
        font_family=t.font_family,
        color_scheme_seed=c.accent_purple,
        scaffold_bgcolor=c.bg,
        canvas_color=c.bg,
        card_bgcolor=c.surface,
        divider_color=c.border,
        text_theme=tt,
        primary_text_theme=tt,
        filled_button_theme=ft.FilledButtonTheme(
            style=ft.ButtonStyle(
                text_style=btn_text_style,
                shape=btn_shape,
            )
        ),
        outlined_button_theme=ft.OutlinedButtonTheme(
            style=ft.ButtonStyle(
                text_style=btn_text_style,
                side=ft.BorderSide(width=sz.border_width, color=c.border),
                shape=btn_shape,
            )
        ),
        color_scheme=ft.ColorScheme(
            primary=c.accent_purple,
            on_primary=c.bg,
            secondary=c.accent_blue,
            on_secondary=c.bg,
            surface=c.bg,
            on_surface=c.text_primary,
            on_surface_variant=c.text_secondary,
            surface_container=c.surface,
            surface_container_high=c.surface_alt,
            surface_container_lowest=c.bg,
            outline=c.border,
            error=c.error,
            on_error=c.bg,
        ),
    )


def apply_app_theme(
    page: ft.Page,
    tokens: ThemeTokens = THEME,
    *,
    mode: str = "light",
) -> None:
    """Apply light or dark theme end-to-end to a Flet page."""
    resolved_mode = "dark" if str(mode).strip().lower() == "dark" else "light"
    theme = build_flet_theme(tokens)
    page.theme_mode = ft.ThemeMode.DARK if resolved_mode == "dark" else ft.ThemeMode.LIGHT
    page.bgcolor = tokens.colors.bg
    page.theme = theme
    page.dark_theme = build_flet_theme(DARK_THEME)


def _write_if_changed(path: Path, content: str) -> None:
    """Write text only when changed to avoid unnecessary hot-reload triggers."""
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def sync_web_assets(
    tokens: ThemeTokens = THEME,
    assets_dir: Optional[Path] = None,
    app_name: str = "MediDrishti AI",
) -> None:
    """Generate web index.html and manifest.json directly from THEME tokens."""
    target_dir = assets_dir or (Path(__file__).resolve().parent / "assets")
    c = tokens.colors
    t = tokens.typography

    index_html = f"""<!DOCTYPE html>
<html>

<head>
  <base href="/">

  <meta charset="UTF-8">
  <meta content="IE=Edge" http-equiv="X-UA-Compatible">
  <meta name="description" content="{app_name}">

  <!-- Lays the loading screen out at the device width until the Flutter engine
       starts and replaces this tag with its own. -->
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">

  <!-- iOS meta tags & icons -->
  <meta name="mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="default">
  <meta name="apple-mobile-web-app-title" content="{app_name}">
  <link rel="apple-touch-icon" href="icons/apple-touch-icon-192.png">

  <!-- Favicon -->
  <link rel="icon" type="image/png" href="favicon.png" />

  <title>{app_name}</title>
  <link rel="manifest" href="manifest.json">

  <script>
    window.addEventListener('pageshow', (event) => {{
      if (event.persisted &&
        navigator.vendor && navigator.vendor.startsWith('Apple')) {{
        window.location.reload();
      }}
    }});
  </script>

  <script>
    var flet = {{
      pyodide: false,
      multiView: false,
      noCdn: false,
      webSocketEndpoint: "/ws",
      entrypointBaseUrl: "/",
      assetBase: "/",
      routeUrlStrategy: "path",
      canvasKitBaseUrl: null,
      pyodideUrl: "/pyodide/pyodide.mjs",
      webRenderer: "auto",
      fontFallbackBaseUrl: null,
      appPackageUrl: "app.tar.gz"
    }}

    flet.flutterAppLoaded = new Promise((resolve) => {{
      flet.flutterAppResolve = resolve;
    }});

    flet.flutterAppLoaded.then((flutterApp) => {{
      console.log("Flutter app loaded");
    }});
  </script>

  <!-- fletAppConfig -->

  <script src="python.js"></script>
</head>

<body style="background: {c.bg}; font-family: '{t.font_family}', sans-serif; margin: 0; padding: 0;">
  <div id="loading" role="status" aria-label="Loading">
    <style>
      html, body {{
        background: {c.bg};
        font-family: '{t.font_family}', sans-serif;
        margin: 0;
        padding: 0;
      }}

      #loading {{
        position: fixed;
        inset: 0;
        background: {c.bg};
      }}
    </style>
  </div>
  <script src="flutter_bootstrap.js" async></script>
</body>
</html>
"""

    manifest = {
        "name": app_name,
        "short_name": app_name,
        "start_url": ".",
        "display": "standalone",
        "background_color": c.bg,
        "theme_color": c.accent_purple,
        "description": app_name,
        "orientation": "natural",
        "prefer_related_applications": False,
        "icons": [
            {"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {
                "src": "icons/icon-maskable-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "maskable",
            },
            {
                "src": "icons/icon-maskable-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }

    _write_if_changed(target_dir / "index.html", index_html)
    _write_if_changed(target_dir / "manifest.json", json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    sync_web_assets(THEME)
