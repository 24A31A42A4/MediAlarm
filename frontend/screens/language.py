"""Language selection screen supporting English, Hindi, and Telugu."""

import inspect
from collections.abc import Callable
from typing import Any, Optional

import flet as ft

try:
    from components.layout import make_brand_logo, make_text, render_centered_mobile_form
    from services.i18n import DEFAULT_LANGUAGE, LANGUAGE_OPTIONS, get_strings
    from theme import THEME, ThemeTokens
except ImportError:
    from frontend.components.layout import make_brand_logo, make_text, render_centered_mobile_form
    from frontend.services.i18n import DEFAULT_LANGUAGE, LANGUAGE_OPTIONS, get_strings
    from frontend.theme import THEME, ThemeTokens


def show_language(
    page: ft.Page,
    on_continue: Optional[Callable[[str], Any]] = None,
    tokens: ThemeTokens = THEME,
    initial_language: str = DEFAULT_LANGUAGE,
) -> None:
    """Render mobile-first language selection for English, Hindi, and Telugu."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography

    selected: dict[str, str] = {"code": initial_language}
    strings = get_strings(selected["code"])

    title = make_text(
        strings["language_title"],
        tokens=tokens,
        size=t.h2,
        weight=t.weight_bold,
        color=c.text_primary,
    )

    continue_label = make_text(
        strings["continue_btn"],
        tokens=tokens,
        size=t.body,
        weight=t.weight_medium,
        color=c.bg,
    )

    continue_button = ft.FilledButton(
        content=continue_label,
        bgcolor=c.accent_purple,
        color=c.bg,
        height=sz.button_height,
        expand=True,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=r.md)),
    )

    option_cards: dict[str, ft.Container] = {}
    option_icons: dict[str, ft.Icon] = {}

    def _sync_selection() -> None:
        cur = selected["code"]
        cur_strings = get_strings(cur)
        title.value = cur_strings["language_title"]
        continue_label.value = cur_strings["continue_btn"]

        for opt in LANGUAGE_OPTIONS:
            is_selected = opt.code == cur
            option_cards[opt.code].bgcolor = c.surface_alt if is_selected else c.bg
            option_cards[opt.code].border = ft.Border.all(
                width=sz.border_focus_width if is_selected else sz.border_width,
                color=c.accent_purple if is_selected else c.border,
            )
            option_icons[opt.code].visible = is_selected
        page.update()

    def _select_language(code: str) -> None:
        selected["code"] = code
        _sync_selection()

    async def _handle_continue(_e: Any) -> None:
        if on_continue is not None:
            result = on_continue(selected["code"])
            if inspect.isawaitable(result):
                await result

    continue_button.on_click = _handle_continue

    option_controls: list[ft.Control] = []
    for opt in LANGUAGE_OPTIONS:
        is_selected = opt.code == selected["code"]
        check_icon = ft.Icon(
            ft.Icons.CHECK_CIRCLE,
            size=sz.icon_md,
            color=c.accent_purple,
            visible=is_selected,
        )
        option_icons[opt.code] = check_icon

        labels = ft.Column(
            tight=True,
            spacing=s.xxs,
            controls=[
                make_text(
                    opt.native_label,
                    tokens=tokens,
                    size=t.body,
                    weight=t.weight_semibold,
                    color=c.text_primary,
                ),
                make_text(
                    opt.subtitle,
                    tokens=tokens,
                    size=t.caption,
                    color=c.text_secondary,
                ),
            ],
        )

        card = ft.Container(
            padding=ft.Padding.symmetric(horizontal=s.md, vertical=s.md),
            border_radius=r.md,
            bgcolor=c.surface_alt if is_selected else c.bg,
            border=ft.Border.all(
                width=sz.border_focus_width if is_selected else sz.border_width,
                color=c.accent_purple if is_selected else c.border,
            ),
            ink=True,
            on_click=lambda _e, code=opt.code: _select_language(code),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[labels, check_icon],
            ),
        )
        option_cards[opt.code] = card
        option_controls.append(card)

    render_centered_mobile_form(
        page,
        controls=[
            ft.Container(alignment=ft.Alignment.CENTER, content=make_brand_logo(tokens)),
            title,
            *option_controls,
            ft.Row(controls=[continue_button]),
        ],
        tokens=tokens,
    )
