"""App opening launcher screen with zoom-in and upward reveal animation."""

import asyncio
import inspect
from collections.abc import Callable
from typing import Any, Optional

import flet as ft

try:
    from theme import THEME, ThemeTokens
except ImportError:
    from frontend.theme import THEME, ThemeTokens


def show_launcher(
    page: ft.Page,
    on_complete: Optional[Callable[[], Any]] = None,
    tokens: ThemeTokens = THEME,
) -> None:
    """Render the opening launcher screen using shared theme tokens."""
    sz = tokens.sizes
    page.bgcolor = tokens.colors.bg
    page.padding = 0
    page.vertical_alignment = ft.MainAxisAlignment.CENTER
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    logo = ft.Image(
        src="icon.png",
        width=sz.launcher_logo_size,
        height=sz.launcher_logo_size,
        fit=ft.BoxFit.CONTAIN,
        scale=ft.Scale(scale=0.55),
        offset=ft.Offset(x=0, y=0.35),
        opacity=0.0,
        animate_scale=ft.Animation(duration=800, curve=ft.AnimationCurve.EASE_OUT_CUBIC),
        animate_offset=ft.Animation(duration=800, curve=ft.AnimationCurve.EASE_OUT_CUBIC),
        animate_opacity=ft.Animation(duration=600, curve=ft.AnimationCurve.EASE_OUT),
    )

    container = ft.Container(
        content=logo,
        bgcolor=tokens.colors.bg,
        alignment=ft.Alignment.CENTER,
        expand=True,
    )

    page.controls.clear()
    page.add(container)
    page.update()

    async def _play_opening_animation() -> None:
        # Allow the initial off-center scaled frame to paint before animating in.
        await asyncio.sleep(0.1)
        logo.scale = ft.Scale(scale=1.0)
        logo.offset = ft.Offset(x=0, y=0)
        logo.opacity = 1.0
        page.update()

        if on_complete is not None:
            await asyncio.sleep(0.5)
            result = on_complete()
            if inspect.isawaitable(result):
                await result

    page.run_task(_play_opening_animation)
