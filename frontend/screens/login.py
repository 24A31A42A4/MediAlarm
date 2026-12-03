"""Phone number and frontend POC OTP login screen."""

import inspect
import secrets
from collections.abc import Callable
from typing import Any, Optional

import flet as ft

try:
    from components.layout import (
        build_input_border,
        digits_filter,
        make_brand_logo,
        make_text,
        render_centered_mobile_form,
    )
    from components.loader import hide_loader, show_loader
    from services.api import ApiError
    from services.i18n import DEFAULT_LANGUAGE, get_strings
    from theme import THEME, ThemeTokens, text_style
except ImportError:
    from frontend.components.layout import (
        build_input_border,
        digits_filter,
        make_brand_logo,
        make_text,
        render_centered_mobile_form,
    )
    from frontend.components.loader import hide_loader, show_loader
    from frontend.services.api import ApiError
    from frontend.services.i18n import DEFAULT_LANGUAGE, get_strings
    from frontend.theme import THEME, ThemeTokens, text_style


def _generate_poc_otp() -> str:
    """Generate a 4-digit OTP locally on the frontend for POC verification."""
    return f"{secrets.randbelow(10000):04d}"


def show_login(
    page: ft.Page,
    language: str = DEFAULT_LANGUAGE,
    tokens: ThemeTokens = THEME,
    on_verified: Optional[Callable[[str], Any]] = None,
    on_back: Optional[Callable[[], Any]] = None,
) -> None:
    """Render centered, localized phone number and frontend POC OTP verification."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography
    strings = get_strings(language)

    state: dict[str, str] = {"step": "phone", "phone": "", "otp": ""}

    title = make_text(
        strings["phone_title"],
        tokens=tokens,
        size=t.h2,
        weight=t.weight_bold,
        color=c.text_primary,
    )

    helper_text = make_text(
        "",
        tokens=tokens,
        size=t.label,
        color=c.text_secondary,
        visible=False,
    )

    error_text = make_text(
        "",
        tokens=tokens,
        size=t.label,
        weight=t.weight_medium,
        color=c.error,
        visible=False,
    )

    input_border = build_input_border(tokens)
    field_text_style = text_style(tokens, size=t.body, color=c.text_primary)
    field_hint_style = text_style(tokens, size=t.body, color=c.text_secondary)
    field_padding = ft.Padding.symmetric(horizontal=s.md, vertical=s.md)

    phone_input = ft.TextField(
        value="",
        hint_text=strings["phone_hint"],
        hint_style=field_hint_style,
        expand=True,
        keyboard_type=ft.KeyboardType.PHONE,
        input_filter=digits_filter(10),
        text_size=t.body,
        text_style=field_text_style,
        color=c.text_primary,
        border=ft.NoInputBorder(),
        content_padding=field_padding,
    )

    phone_field_box = ft.Container(
        border_radius=r.md,
        bgcolor=c.bg,
        border=ft.Border.all(width=sz.border_width, color=c.border),
        content=ft.Row(
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=s.md),
                    content=make_text(
                        "+91",
                        tokens=tokens,
                        size=t.body,
                        weight=t.weight_semibold,
                        color=c.text_primary,
                    ),
                ),
                ft.Container(width=sz.border_width, height=s.lg, bgcolor=c.border),
                phone_input,
            ],
        ),
    )

    def _on_phone_focus(_e: Any) -> None:
        phone_field_box.border = ft.Border.all(width=sz.border_focus_width, color=c.accent_purple)
        page.update()

    def _on_phone_blur(_e: Any) -> None:
        phone_field_box.border = ft.Border.all(width=sz.border_width, color=c.border)
        page.update()

    phone_input.on_focus = _on_phone_focus
    phone_input.on_blur = _on_phone_blur

    otp_input = ft.TextField(
        value="",
        hint_text=strings["otp_hint"],
        hint_style=field_hint_style,
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=digits_filter(4),
        text_size=t.body,
        text_style=field_text_style,
        color=c.text_primary,
        border=input_border,
        content_padding=field_padding,
        visible=False,
    )

    def _set_error(message: str) -> None:
        error_text.value = message
        error_text.visible = bool(message)

    def _show_phone_step() -> None:
        state["step"] = "phone"
        title.value = strings["phone_title"]
        helper_text.visible = False
        phone_field_box.visible = True
        otp_input.visible = False
        otp_input.value = ""
        get_otp_btn.visible = True
        verify_btn.visible = False
        back_btn.visible = on_back is not None
        _set_error("")
        page.update()

    def _show_otp_step(phone: str) -> None:
        state["step"] = "otp"
        state["phone"] = phone
        state["otp"] = _generate_poc_otp()
        title.value = strings["otp_title"]
        helper_text.value = strings["poc_otp_label"].format(phone=phone, otp=state["otp"])
        helper_text.visible = True
        phone_field_box.visible = False
        otp_input.value = ""
        otp_input.visible = True
        get_otp_btn.visible = False
        verify_btn.visible = True
        back_btn.visible = True
        _set_error("")
        page.update()

    async def _on_back(_e: Any) -> None:
        if state.get("step") == "otp":
            _show_phone_step()
            return
        if on_back is not None:
            result = on_back()
            if inspect.isawaitable(result):
                await result

    def _on_get_otp(_e: Any) -> None:
        phone = (phone_input.value or "").strip()
        if len(phone) != 10 or not phone.isdigit():
            _set_error(strings["invalid_phone_error"])
            page.update()
            return
        _show_otp_step(phone)

    button_shape = ft.RoundedRectangleBorder(radius=r.md)

    get_otp_button = ft.FilledButton(
        content=make_text(
            strings["get_otp_btn"],
            tokens=tokens,
            size=t.body,
            weight=t.weight_medium,
            color=c.bg,
        ),
        bgcolor=c.accent_purple,
        color=c.bg,
        height=sz.button_height,
        expand=True,
        style=ft.ButtonStyle(shape=button_shape),
        on_click=_on_get_otp,
    )

    verify_button = ft.FilledButton(
        content=make_text(
            strings["verify_btn"],
            tokens=tokens,
            size=t.body,
            weight=t.weight_medium,
            color=c.bg,
        ),
        bgcolor=c.accent_purple,
        color=c.bg,
        height=sz.button_height,
        expand=True,
        style=ft.ButtonStyle(shape=button_shape),
    )

    async def _on_verify(_e: Any) -> None:
        entered = (otp_input.value or "").strip()
        if len(entered) != 4 or not entered.isdigit():
            _set_error(strings["missing_otp_error"])
            page.update()
            return
        if entered != state["otp"]:
            _set_error(strings["invalid_otp_error"])
            page.update()
            return

        _set_error("")
        if on_verified is None:
            return

        verify_button.disabled = True
        show_loader(page, tokens=tokens)
        try:
            result = on_verified(state["phone"])
            if inspect.isawaitable(result):
                await result
        except ApiError as exc:
            detail = f"HTTP {exc.status_code}" if exc.status_code else str(exc)
            _set_error(f"{strings['network_error']} ({detail})")
        finally:
            hide_loader(page)
            verify_button.disabled = False
            page.update()

    verify_button.on_click = _on_verify
    phone_input.on_submit = _on_get_otp
    otp_input.on_submit = _on_verify

    get_otp_btn = ft.Row(controls=[get_otp_button])
    verify_btn = ft.Row(visible=False, controls=[verify_button])

    back_btn = ft.Row(
        visible=on_back is not None,
        controls=[
            ft.OutlinedButton(
                content=make_text(
                    strings["back_btn"],
                    tokens=tokens,
                    size=t.body,
                    weight=t.weight_medium,
                    color=c.text_secondary,
                ),
                height=sz.button_secondary_height,
                expand=True,
                style=ft.ButtonStyle(
                    color=c.text_secondary,
                    side=ft.BorderSide(width=sz.border_width, color=c.border),
                    shape=button_shape,
                ),
                on_click=_on_back,
            )
        ],
    )

    render_centered_mobile_form(
        page,
        controls=[
            ft.Container(alignment=ft.Alignment.CENTER, content=make_brand_logo(tokens)),
            title,
            helper_text,
            phone_field_box,
            otp_input,
            error_text,
            get_otp_btn,
            verify_btn,
            back_btn,
        ],
        tokens=tokens,
    )
