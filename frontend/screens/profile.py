"""Unified user Profile screen (first-time setup and profile editing)."""

import inspect
from collections.abc import Callable
from typing import Any, Optional

import flet as ft

try:
    from components.layout import make_text
    from components.loader import hide_loader, show_loader
    from components.profile_form import (
        build_meal_time_fields,
        build_profile_fields,
        get_user_initial,
        make_initial_avatar,
        validate_profile_values,
    )
    from services.api import ApiError, complete_registration
    from services.i18n import DEFAULT_LANGUAGE, LANGUAGE_OPTIONS, get_strings
    from theme import THEME, ThemeTokens
except ImportError:
    from frontend.components.layout import make_text
    from frontend.components.loader import hide_loader, show_loader
    from frontend.components.profile_form import (
        build_meal_time_fields,
        build_profile_fields,
        get_user_initial,
        make_initial_avatar,
        validate_profile_values,
    )
    from frontend.services.api import ApiError, complete_registration
    from frontend.services.i18n import DEFAULT_LANGUAGE, LANGUAGE_OPTIONS, get_strings
    from frontend.theme import THEME, ThemeTokens


def build_profile_body(
    page: ft.Page,
    *,
    user: dict[str, Any],
    token: str,
    tokens: ThemeTokens = THEME,
    on_back: Optional[Callable[[], Any]] = None,
    on_saved: Optional[Callable[[dict[str, Any]], Any]] = None,
    on_logout: Optional[Callable[[], Any]] = None,
) -> ft.Control:
    """Build reusable Profile form body for standalone or tabbed embedding."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography

    selected_lang: dict[str, str] = {
        "code": user.get("language_preference") or DEFAULT_LANGUAGE
    }
    strings = get_strings(selected_lang["code"])

    phone_number = user.get("phone_number") or ""
    full_name_initial = user.get("full_name") or ""
    age_initial = str(user["age"]) if user.get("age") is not None else ""
    gender_initial = user.get("gender")
    is_new_profile = not (
        full_name_initial.strip() and age_initial and gender_initial
    )

    async def _handle_back(_e: Any) -> None:
        if on_back is not None:
            result = on_back()
            if inspect.isawaitable(result):
                await result

    header_title = make_text(
        strings["registration_title"] if is_new_profile else strings["profile_title"],
        tokens=tokens,
        size=t.h2,
        weight=t.weight_bold,
        color=c.text_primary,
    )

    top_controls: list[ft.Control] = []
    if on_back is not None:
        top_controls.append(
            ft.IconButton(
                icon=ft.Icons.ARROW_BACK,
                icon_color=c.text_primary,
                icon_size=sz.icon_md,
                on_click=_handle_back,
            )
        )
    top_controls.append(header_title)

    top_bar = ft.Row(
        spacing=s.sm,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=top_controls,
    )

    avatar = make_initial_avatar(
        full_name_initial,
        size=sz.profile_avatar_size,
        tokens=tokens,
        text_size=t.h1,
    )
    avatar_text: ft.Text = avatar.content

    phone_label = make_text(
        strings["phone_label"],
        tokens=tokens,
        size=t.caption,
        color=c.text_secondary,
    )
    phone_value = make_text(
        f"+91 {phone_number}",
        tokens=tokens,
        size=t.body,
        weight=t.weight_semibold,
        color=c.text_primary,
    )

    profile_summary = ft.Row(
        spacing=s.md,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            avatar,
            ft.Column(tight=True, spacing=s.xxs, controls=[phone_label, phone_value]),
        ],
    )

    language_label = make_text(
        strings["language_label"],
        tokens=tokens,
        size=t.label,
        weight=t.weight_semibold,
        color=c.text_primary,
    )

    (
        name_group,
        name_input,
        age_group,
        age_input,
        gender_group,
        selected_gender,
        update_field_strings,
    ) = build_profile_fields(
        page,
        strings,
        tokens=tokens,
        initial_name=full_name_initial,
        initial_age=age_initial,
        initial_gender=gender_initial,
    )

    meal_times_group, selected_meals, update_meal_strings = build_meal_time_fields(
        page,
        strings,
        tokens=tokens,
        initial_breakfast_time=user.get("breakfast_time"),
        initial_lunch_time=user.get("lunch_time"),
        initial_dinner_time=user.get("dinner_time"),
    )

    error_text = make_text(
        "",
        tokens=tokens,
        size=t.label,
        weight=t.weight_medium,
        color=c.error,
        visible=False,
    )

    save_label = make_text(
        strings["save_btn"],
        tokens=tokens,
        size=t.body,
        weight=t.weight_medium,
        color=c.bg,
    )
    sign_out_label = make_text(
        strings["sign_out_btn"],
        tokens=tokens,
        size=t.body,
        weight=t.weight_medium,
        color=c.error,
    )

    lang_cards: dict[str, ft.Container] = {}
    lang_texts: dict[str, ft.Text] = {}

    def _sync_language_styles() -> None:
        cur = selected_lang["code"]
        cur_strings = get_strings(cur)
        header_title.value = (
            cur_strings["registration_title"]
            if is_new_profile
            else cur_strings["profile_title"]
        )
        phone_label.value = cur_strings["phone_label"]
        language_label.value = cur_strings["language_label"]
        save_label.value = cur_strings["save_btn"]
        sign_out_label.value = cur_strings["sign_out_btn"]
        update_field_strings(cur_strings)
        update_meal_strings(cur_strings)

        for opt in LANGUAGE_OPTIONS:
            is_selected = opt.code == cur
            lang_cards[opt.code].bgcolor = c.surface_alt if is_selected else c.bg
            lang_cards[opt.code].border = ft.Border.all(
                width=sz.border_focus_width if is_selected else sz.border_width,
                color=c.accent_purple if is_selected else c.border,
            )
            lang_texts[opt.code].color = c.accent_purple if is_selected else c.text_primary
            lang_texts[opt.code].weight = t.weight_semibold if is_selected else t.weight_medium

    def _select_language(code: str) -> None:
        selected_lang["code"] = code
        _sync_language_styles()
        page.update()

    lang_row_controls: list[ft.Control] = []
    for opt in LANGUAGE_OPTIONS:
        lbl = make_text(
            opt.native_label,
            tokens=tokens,
            size=t.label,
            weight=t.weight_medium,
            color=c.text_primary,
        )
        lang_texts[opt.code] = lbl
        card = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=s.sm, vertical=s.md),
            border_radius=r.md,
            bgcolor=c.bg,
            border=ft.Border.all(width=sz.border_width, color=c.border),
            alignment=ft.Alignment.CENTER,
            ink=True,
            on_click=lambda _e, code=opt.code: _select_language(code),
            content=lbl,
        )
        lang_cards[opt.code] = card
        lang_row_controls.append(card)

    _sync_language_styles()

    language_group = ft.Column(
        tight=True,
        spacing=s.sm,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[language_label, ft.Row(spacing=s.sm, controls=lang_row_controls)],
    )

    save_button = ft.FilledButton(
        content=save_label,
        bgcolor=c.accent_purple,
        color=c.bg,
        height=sz.button_height,
        expand=True,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=r.md)),
    )

    def _sync_avatar_initial(_e: Any) -> None:
        avatar_text.value = get_user_initial(name_input.value)
        page.update()

    name_input.on_change = _sync_avatar_initial

    async def _handle_save(_e: Any) -> None:
        cur_strings = get_strings(selected_lang["code"])
        parsed, err = validate_profile_values(
            name_input.value,
            age_input.value,
            selected_gender["value"],
            cur_strings,
        )
        if parsed is None:
            error_text.value = err
            error_text.visible = True
            page.update()
            return

        full_name, age, gender = parsed
        error_text.visible = False
        save_button.disabled = True
        show_loader(page, tokens=tokens)
        page.update()

        try:
            updated = await complete_registration(
                token,
                phone_number=phone_number,
                language_preference=selected_lang["code"],
                full_name=full_name,
                age=age,
                gender=gender,
                breakfast_time=selected_meals["breakfast_time"],
                lunch_time=selected_meals["lunch_time"],
                dinner_time=selected_meals["dinner_time"],
            )
            if on_saved is not None:
                result = on_saved(updated)
                if inspect.isawaitable(result):
                    await result
            else:
                save_button.disabled = False
                page.update()
        except ApiError as exc:
            save_button.disabled = False
            detail = f"HTTP {exc.status_code}" if exc.status_code else str(exc)
            error_text.value = f"{cur_strings['network_error']} ({detail})"
            error_text.visible = True
            page.update()
        finally:
            hide_loader(page)

    save_button.on_click = _handle_save

    async def _handle_logout(_e: Any) -> None:
        if on_logout is not None:
            result = on_logout()
            if inspect.isawaitable(result):
                await result

    sign_out_button = ft.OutlinedButton(
        icon=ft.Icons.LOGOUT,
        icon_color=c.error,
        content=sign_out_label,
        height=sz.button_secondary_height,
        expand=True,
        style=ft.ButtonStyle(
            color=c.error,
            side=ft.BorderSide(width=sz.border_width, color=c.error),
            shape=ft.RoundedRectangleBorder(radius=r.md),
        ),
        on_click=_handle_logout,
    )

    return ft.Container(
        max_width=sz.mobile_max_width,
        padding=ft.Padding.symmetric(horizontal=s.lg, vertical=s.md),
        content=ft.Column(
            tight=True,
            spacing=s.md,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                top_bar,
                profile_summary,
                language_group,
                name_group,
                age_group,
                gender_group,
                meal_times_group,
                error_text,
                ft.Row(controls=[save_button]),
                ft.Container(
                    padding=ft.Padding.only(top=s.sm),
                    content=ft.Column(
                        tight=True,
                        spacing=s.md,
                        controls=[
                            ft.Divider(height=sz.border_width, color=c.border),
                            ft.Row(controls=[sign_out_button]),
                        ],
                    ),
                ),
            ],
        ),
    )


def show_profile(
    page: ft.Page,
    *,
    user: dict[str, Any],
    token: str,
    tokens: ThemeTokens = THEME,
    on_back: Optional[Callable[[], Any]] = None,
    on_saved: Optional[Callable[[dict[str, Any]], Any]] = None,
    on_logout: Optional[Callable[[], Any]] = None,
) -> None:
    """Render Profile screen; navigates via on_saved after persisting to backend."""
    c = tokens.colors
    body = build_profile_body(
        page,
        user=user,
        token=token,
        tokens=tokens,
        on_back=on_back,
        on_saved=on_saved,
        on_logout=on_logout,
    )

    page.bgcolor = c.bg
    page.padding = 0
    page.vertical_alignment = ft.MainAxisAlignment.START
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    page.controls.clear()
    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Container(
                bgcolor=c.bg,
                alignment=ft.Alignment.TOP_CENTER,
                expand=True,
                content=ft.Column(
                    scroll=ft.ScrollMode.AUTO,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[body],
                ),
            ),
        )
    )
    page.update()
