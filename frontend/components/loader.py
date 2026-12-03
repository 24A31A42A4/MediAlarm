"""Centralized small circular loading indicator for MediDrishti AI."""

import flet as ft

try:
    from theme import THEME, ThemeTokens
except ImportError:
    from frontend.theme import THEME, ThemeTokens

_LOADER_OVERLAY_KEY = "_medidrishti_central_loader"


def build_loader_content(
    *,
    tokens: ThemeTokens = THEME,
    visible: bool = True,
) -> ft.Container:
    """Build the small centered circular loading ring."""
    c = tokens.colors
    sz = tokens.sizes

    return ft.Container(
        visible=visible,
        opacity=1.0 if visible else 0.0,
        scale=ft.Scale(scale=1.0 if visible else 0.9),
        animate_opacity=ft.Animation(duration=200, curve=ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(duration=200, curve=ft.AnimationCurve.EASE_OUT_CUBIC),
        alignment=ft.Alignment.CENTER,
        content=ft.ProgressRing(
            width=sz.loader_size,
            height=sz.loader_size,
            stroke_width=sz.loader_stroke,
            color=c.accent_purple,
        ),
    )


def hide_loader(page: ft.Page) -> None:
    """Remove any active central loading overlay from page.overlay."""
    overlays = getattr(page, "overlay", None)
    if not isinstance(overlays, list):
        return
    to_remove = [
        ctrl for ctrl in overlays if getattr(ctrl, "data", None) == _LOADER_OVERLAY_KEY
    ]
    for ctrl in to_remove:
        overlays.remove(ctrl)
    if to_remove:
        page.update()


def show_loader(
    page: ft.Page,
    _label: str = "",
    *,
    tokens: ThemeTokens = THEME,
) -> None:
    """Display the small centralized circular loading ring over the current page."""
    hide_loader(page)
    overlays = getattr(page, "overlay", None)
    if not isinstance(overlays, list):
        return
    c = tokens.colors
    overlay = ft.Container(
        data=_LOADER_OVERLAY_KEY,
        bgcolor=ft.Colors.with_opacity(0.6, c.bg),
        expand=True,
        alignment=ft.Alignment.CENTER,
        content=build_loader_content(tokens=tokens, visible=True),
    )
    overlays.append(overlay)
    page.update()
