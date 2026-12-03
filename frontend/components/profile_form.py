"""Shared avatar and profile form helpers driven by THEME tokens."""

from datetime import datetime, time as dt_time
from typing import Any, Callable, Optional

import flet as ft

try:
    from components.layout import build_input_border, digits_filter, make_text
    from theme import THEME, ThemeTokens, text_style
except ImportError:
    from frontend.components.layout import build_input_border, digits_filter, make_text
    from frontend.theme import THEME, ThemeTokens, text_style


def get_user_initial(full_name: str | None) -> str:
    """Return the uppercased first character of full_name, defaulting to 'U'."""
    cleaned = (full_name or "").strip()
    return cleaned[0].upper() if cleaned else "U"


def make_initial_avatar(
    full_name: str | None,
    *,
    size: int,
    tokens: ThemeTokens = THEME,
    text_size: int | None = None,
    on_click: Optional[Callable[[Any], Any]] = None,
) -> ft.Container:
    """Build a circular user initial avatar styled from THEME tokens."""
    c = tokens.colors
    t = tokens.typography
    initial_text = make_text(
        get_user_initial(full_name),
        tokens=tokens,
        size=text_size if text_size is not None else t.body,
        weight=t.weight_bold,
        color=c.bg,
    )
    return ft.Container(
        width=size,
        height=size,
        border_radius=size // 2,
        bgcolor=c.accent_purple,
        alignment=ft.Alignment.CENTER,
        ink=on_click is not None,
        on_click=on_click,
        content=initial_text,
    )


def build_profile_fields(
    page: ft.Page,
    strings: dict[str, str],
    *,
    tokens: ThemeTokens = THEME,
    initial_name: str = "",
    initial_age: str = "",
    initial_gender: Optional[str] = None,
) -> tuple[
    ft.Column,
    ft.TextField,
    ft.Column,
    ft.TextField,
    ft.Column,
    dict[str, Optional[str]],
    Callable[[dict[str, str]], None],
]:
    """Build labeled name, age, and gender field groups with a live localization updater."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography

    input_border = build_input_border(tokens)
    field_text_style = text_style(tokens, size=t.body, color=c.text_primary)
    field_hint_style = text_style(tokens, size=t.body, color=c.text_secondary)
    field_padding = ft.Padding.symmetric(horizontal=s.md, vertical=s.md)

    name_label = make_text(
        strings["full_name_hint"],
        tokens=tokens,
        size=t.label,
        weight=t.weight_semibold,
        color=c.text_primary,
    )
    name_input = ft.TextField(
        value=initial_name,
        hint_text=strings["full_name_hint"],
        hint_style=field_hint_style,
        keyboard_type=ft.KeyboardType.NAME,
        text_size=t.body,
        text_style=field_text_style,
        color=c.text_primary,
        border=input_border,
        content_padding=field_padding,
    )
    name_group = ft.Column(
        tight=True,
        spacing=s.sm,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[name_label, name_input],
    )

    age_label = make_text(
        strings["age_hint"],
        tokens=tokens,
        size=t.label,
        weight=t.weight_semibold,
        color=c.text_primary,
    )
    age_input = ft.TextField(
        value=initial_age,
        hint_text=strings["age_hint"],
        hint_style=field_hint_style,
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=digits_filter(3),
        text_size=t.body,
        text_style=field_text_style,
        color=c.text_primary,
        border=input_border,
        content_padding=field_padding,
    )
    age_group = ft.Column(
        tight=True,
        spacing=s.sm,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[age_label, age_input],
    )

    gender_label = make_text(
        strings["gender_label"],
        tokens=tokens,
        size=t.label,
        weight=t.weight_semibold,
        color=c.text_primary,
    )

    selected_gender: dict[str, Optional[str]] = {"value": initial_gender}
    gender_keys = (
        ("male", "gender_male"),
        ("female", "gender_female"),
    )
    gender_cards: dict[str, ft.Container] = {}
    gender_texts: dict[str, ft.Text] = {}

    def _sync_gender_styles() -> None:
        cur = selected_gender["value"]
        for code, _ in gender_keys:
            is_selected = code == cur
            gender_cards[code].bgcolor = c.surface_alt if is_selected else c.bg
            gender_cards[code].border = ft.Border.all(
                width=sz.border_focus_width if is_selected else sz.border_width,
                color=c.accent_purple if is_selected else c.border,
            )
            gender_texts[code].color = c.accent_purple if is_selected else c.text_primary
            gender_texts[code].weight = t.weight_semibold if is_selected else t.weight_medium

    def _select_gender(code: str) -> None:
        selected_gender["value"] = code
        _sync_gender_styles()
        page.update()

    row_controls: list[ft.Control] = []
    for code, str_key in gender_keys:
        label_ctrl = make_text(
            strings[str_key],
            tokens=tokens,
            size=t.label,
            weight=t.weight_medium,
            color=c.text_primary,
        )
        gender_texts[code] = label_ctrl
        card = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=s.sm, vertical=s.md),
            border_radius=r.md,
            bgcolor=c.bg,
            border=ft.Border.all(width=sz.border_width, color=c.border),
            alignment=ft.Alignment.CENTER,
            ink=True,
            on_click=lambda _e, chosen=code: _select_gender(chosen),
            content=label_ctrl,
        )
        gender_cards[code] = card
        row_controls.append(card)

    _sync_gender_styles()

    gender_group = ft.Column(
        tight=True,
        spacing=s.sm,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[gender_label, ft.Row(spacing=s.sm, controls=row_controls)],
    )

    def _update_strings(new_strings: dict[str, str]) -> None:
        name_label.value = new_strings["full_name_hint"]
        name_input.hint_text = new_strings["full_name_hint"]
        age_label.value = new_strings["age_hint"]
        age_input.hint_text = new_strings["age_hint"]
        gender_label.value = new_strings["gender_label"]
        for code, str_key in gender_keys:
            gender_texts[code].value = new_strings[str_key]

    return (
        name_group,
        name_input,
        age_group,
        age_input,
        gender_group,
        selected_gender,
        _update_strings,
    )


def validate_profile_values(
    full_name_raw: str | None,
    age_raw: str | None,
    gender: str | None,
    strings: dict[str, str],
) -> tuple[Optional[tuple[str, int, str]], str]:
    """Validate name, age, and gender inputs, returning parsed tuple or error text."""
    full_name = (full_name_raw or "").strip()
    if not full_name:
        return None, strings["invalid_name_error"]

    age_str = (age_raw or "").strip()
    if not age_str.isdigit() or not (0 <= int(age_str) <= 150):
        return None, strings["invalid_age_error"]

    if not gender:
        return None, strings["invalid_gender_error"]

    return (full_name, int(age_str), gender), ""


def _parse_time_value(value: Optional[str], fallback_hour: int) -> dt_time:
    if value:
        for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
            try:
                return datetime.strptime(value.strip().upper(), fmt).time()
            except ValueError:
                continue
    return dt_time(hour=fallback_hour, minute=0)


def build_meal_time_fields(
    page: ft.Page,
    strings: dict[str, str],
    *,
    tokens: ThemeTokens = THEME,
    initial_breakfast_time: Optional[str] = None,
    initial_lunch_time: Optional[str] = None,
    initial_dinner_time: Optional[str] = None,
) -> tuple[ft.Column, dict[str, Optional[str]], Callable[[dict[str, str]], None]]:
    """Build Tiffin/Breakfast, Lunch, and Evening/Dinner TimePicker selector rows."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography

    section_label = make_text(
        strings["meal_timings_label"],
        tokens=tokens,
        size=t.label,
        weight=t.weight_semibold,
        color=c.text_primary,
    )

    selected_meals: dict[str, Optional[str]] = {
        "breakfast_time": initial_breakfast_time,
        "lunch_time": initial_lunch_time,
        "dinner_time": initial_dinner_time,
    }
    current_strings_ref: dict[str, dict[str, str]] = {"strings": strings}

    meal_specs = (
        ("breakfast_time", "breakfast_time_label", 8),
        ("lunch_time", "lunch_time_label", 13),
        ("dinner_time", "dinner_time_label", 20),
    )

    meal_labels: dict[str, ft.Text] = {}
    value_texts: dict[str, ft.Text] = {}
    clear_btns: dict[str, ft.IconButton] = {}

    def _sync_meal_row(key: str) -> None:
        val = selected_meals[key]
        cur_str = current_strings_ref["strings"]
        if val:
            value_texts[key].value = val
            value_texts[key].color = c.text_primary
            value_texts[key].weight = t.weight_medium
            clear_btns[key].visible = True
        else:
            value_texts[key].value = cur_str["select_time_hint"]
            value_texts[key].color = c.text_secondary
            value_texts[key].weight = t.weight_regular
            clear_btns[key].visible = False

    def _open_picker(key: str, label_key: str, default_hour: int) -> None:
        def _on_picked(e: Any) -> None:
            picked = getattr(e.control, "value", None)
            if isinstance(picked, dt_time):
                selected_meals[key] = picked.strftime("%I:%M %p")
                _sync_meal_row(key)
                page.update()

        cur_str = current_strings_ref["strings"]
        picker = ft.TimePicker(
            value=_parse_time_value(selected_meals[key], default_hour),
            hour_format=ft.TimePickerHourFormat.H12,
            help_text=cur_str[label_key],
            on_change=_on_picked,
        )
        page.show_dialog(picker)

    def _clear_meal(key: str) -> None:
        selected_meals[key] = None
        _sync_meal_row(key)
        page.update()

    rows: list[ft.Control] = [section_label]
    for key, label_key, default_hour in meal_specs:
        lbl = make_text(
            strings[label_key],
            tokens=tokens,
            size=t.label,
            weight=t.weight_medium,
            color=c.text_primary,
        )
        val_txt = make_text(
            strings["select_time_hint"],
            tokens=tokens,
            size=t.label,
            color=c.text_secondary,
        )
        clear_btn = ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_color=c.text_secondary,
            icon_size=sz.icon_md,
            visible=False,
            on_click=lambda _e, target_key=key: _clear_meal(target_key),
        )
        meal_labels[key] = lbl
        value_texts[key] = val_txt
        clear_btns[key] = clear_btn
        _sync_meal_row(key)

        rows.append(
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=s.md, vertical=s.sm),
                border_radius=r.md,
                bgcolor=c.bg,
                border=ft.Border.all(width=sz.border_width, color=c.border),
                ink=True,
                on_click=lambda _e, k=key, lk=label_key, hr=default_hour: _open_picker(
                    k, lk, hr
                ),
                content=ft.Row(
                    spacing=s.sm,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            ft.Icons.ACCESS_TIME,
                            size=sz.icon_md,
                            color=c.text_secondary,
                        ),
                        ft.Container(expand=True, content=lbl),
                        val_txt,
                        clear_btn,
                    ],
                ),
            )
        )

    meal_times_group = ft.Column(
        tight=True,
        spacing=s.sm,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=rows,
    )

    def _update_meal_strings(new_strings: dict[str, str]) -> None:
        current_strings_ref["strings"] = new_strings
        section_label.value = new_strings["meal_timings_label"]
        for key, label_key, _hr in meal_specs:
            meal_labels[key].value = new_strings[label_key]
            _sync_meal_row(key)

    return meal_times_group, selected_meals, _update_meal_strings
