"""Foreground dialog and native Android system notification presenter."""

import json
from typing import Any, Awaitable, Callable, Optional

import flet as ft
import flet_notifications as fn

try:
    from components.layout import make_text
    from services.i18n import get_strings
    from theme import THEME, ThemeTokens
except ImportError:
    from frontend.components.layout import make_text
    from frontend.services.i18n import get_strings
    from frontend.theme import THEME, ThemeTokens


def _resolve_med_display(
    notif: dict[str, Any],
    medicines: list[dict[str, Any]],
    uploaded_photos: list[dict[str, Any]],
    language: str = "en",
) -> tuple[str, Any]:
    meds_by_id = {m.get("id"): m for m in medicines if m.get("id") is not None}
    med = meds_by_id.get(notif.get("medicine_id")) or {}
    loc_map = med.get("localized_fields") or {}
    lang_entry = loc_map.get(language) if isinstance(loc_map, dict) else None
    if not isinstance(lang_entry, dict):
        lang_entry = {}
    name = str(lang_entry.get("name") or notif.get("medicine_name") or "—")
    strength = f" ({notif['strength']})" if notif.get("strength") else ""
    label = f"{name}{strength}"

    photo_by_id = {
        p.get("id"): p for p in uploaded_photos if p.get("id") is not None
    }
    thumb_src = None
    for img_id in med.get("image_ids") or []:
        ph = photo_by_id.get(img_id)
        if ph:
            thumb_src = ph.get("preview_bytes") or ph.get("bytes")
            if thumb_src:
                break
    return label, thumb_src


def show_foreground_dialog(
    page: ft.Page,
    *,
    notif: dict[str, Any],
    medicines: list[dict[str, Any]],
    uploaded_photos: list[dict[str, Any]],
    language: str,
    on_respond: Callable[[int, str], Awaitable[None]],
    on_snooze: Callable[[int, int], Awaitable[None]],
    on_dismiss: Callable[[], Awaitable[None]],
    open_snooze: bool = False,
    tokens: ThemeTokens = THEME,
) -> None:
    """Display the single-medicine reminder dialog with Taken, Not Taken, and Snooze."""
    strings = get_strings(language)
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography

    notif_id = int(notif["id"])
    med_label, thumb_src = _resolve_med_display(notif, medicines, uploaded_photos, language)

    content_controls: list[ft.Control] = []
    if thumb_src:
        content_controls.append(
            ft.Container(
                width=sz.thumb_size,
                height=sz.thumb_size,
                border_radius=r.md,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                content=ft.Image(src=thumb_src, fit=ft.BoxFit.COVER),
            )
        )
    content_controls.append(
        make_text(
            med_label,
            tokens=tokens,
            size=t.body,
            weight=t.weight_medium,
            color=c.text_primary,
        )
    )

    acted = {"done": False}

    def _close_dialog() -> None:
        try:
            page.pop_dialog()
        except Exception:
            pass

    async def _handle_respond(choice: str) -> None:
        acted["done"] = True
        _close_dialog()
        await on_respond(notif_id, choice)

    async def _handle_snooze(mins: int) -> None:
        acted["done"] = True
        _close_dialog()
        await on_snooze(notif_id, mins)

    async def _handle_dismiss(_e: Any) -> None:
        if not acted["done"]:
            await on_dismiss()

    snooze_row = ft.Row(
        visible=open_snooze,
        spacing=s.xs,
        controls=[
            ft.OutlinedButton(
                content=make_text(
                    strings["snooze_mins_fmt"].format(mins=mins),
                    tokens=tokens,
                    size=t.caption,
                    weight=t.weight_medium,
                    color=c.accent_purple,
                ),
                style=ft.ButtonStyle(
                    side=ft.BorderSide(width=sz.border_width, color=c.border),
                    shape=ft.RoundedRectangleBorder(radius=r.md),
                ),
                on_click=lambda _e, m=mins: page.run_task(_handle_snooze, m),
            )
            for mins in (2, 3, 5)
        ],
    )

    def _toggle_snooze(_e: Any) -> None:
        snooze_row.visible = not snooze_row.visible
        if snooze_row.page is not None:
            snooze_row.update()

    content_controls.append(
        ft.OutlinedButton(
            icon=ft.Icons.SNOOZE,
            icon_color=c.accent_purple,
            content=make_text(
                strings["snooze_btn"],
                tokens=tokens,
                size=t.label,
                color=c.accent_purple,
            ),
            style=ft.ButtonStyle(
                side=ft.BorderSide(width=sz.border_width, color=c.border),
                shape=ft.RoundedRectangleBorder(radius=r.md),
            ),
            on_click=_toggle_snooze,
        )
    )
    content_controls.append(snooze_row)

    dialog = ft.AlertDialog(
        modal=False,
        bgcolor=c.bg,
        on_dismiss=lambda e: page.run_task(_handle_dismiss, e),
        title=make_text(
            strings["reminder_title"],
            tokens=tokens,
            size=t.h2,
            weight=t.weight_bold,
            color=c.text_primary,
        ),
        content=ft.Column(
            tight=True,
            spacing=s.sm,
            controls=content_controls,
        ),
        actions=[
            ft.OutlinedButton(
                content=make_text(
                    strings["not_taken_btn"],
                    tokens=tokens,
                    size=t.label,
                    weight=t.weight_medium,
                    color=c.error,
                ),
                style=ft.ButtonStyle(
                    side=ft.BorderSide(width=sz.border_width, color=c.error),
                    shape=ft.RoundedRectangleBorder(radius=r.md),
                ),
                on_click=lambda _e: page.run_task(_handle_respond, "not_taken"),
            ),
            ft.FilledButton(
                content=make_text(
                    strings["taken_btn"],
                    tokens=tokens,
                    size=t.label,
                    weight=t.weight_medium,
                    color=c.bg,
                ),
                bgcolor=c.success,
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=r.md)),
                on_click=lambda _e: page.run_task(_handle_respond, "taken"),
            ),
        ],
    )
    page.show_dialog(dialog)


def build_alarm_notification_options() -> fn.NotificationOptions:
    """Build high-priority Android alarm channel options with full-screen intent and insistent sound."""
    channel = fn.NotificationChannel(
        id="medidrishti_alarm_v2",
        name="Medicine Alarms",
        description="High-priority medication reminder alarms",
        importance=fn.AndroidImportance.MAX,
        bypass_dnd=True,
        play_sound=True,
        enable_vibration=True,
        enable_lights=True,
        audio_attributes_usage=fn.AndroidAudioAttributesUsage.ALARM,
    )
    return fn.NotificationOptions(
        android=fn.AndroidOptions(
            channel=channel,
            priority=fn.AndroidPriority.MAX,
            category=fn.AndroidCategory.ALARM,
            visibility=fn.AndroidVisibility.PUBLIC,
            full_screen_intent=True,
            ongoing=True,
            additional_flags=fn.AndroidFlag.INSISTENT,
            auto_cancel=False,
        )
    )


async def show_system_notification(
    notifications_service: fn.Notifications,
    *,
    notif: dict[str, Any],
    medicines: list[dict[str, Any]],
    uploaded_photos: list[dict[str, Any]],
    language: str,
) -> None:
    """Fire a native Android alarm notification with Taken, Not Taken, and Snooze actions."""
    strings = get_strings(language)
    notif_id = int(notif["id"])
    med_label, _ = _resolve_med_display(notif, medicines, uploaded_photos, language)
    food = notif.get("food_instruction")
    body = f"{med_label} — {food}" if food else med_label
    await notifications_service.show(
        notif_id,
        title=strings["reminder_title"],
        body=body,
        payload=json.dumps({"notification_id": notif_id}),
        actions=[
            fn.NotificationAction(id="taken", title=strings["taken_btn"]),
            fn.NotificationAction(id="not_taken", title=strings["not_taken_btn"]),
            fn.NotificationAction(id="snooze", title=strings["snooze_btn"]),
        ],
        options=build_alarm_notification_options(),
    )
