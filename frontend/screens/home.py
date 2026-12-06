"""Mobile-first Home shell with 4 bottom tabs (Home, Gallery, Response, Profile) and center + Scan."""

import asyncio
import inspect
from collections.abc import Callable
from datetime import datetime, time as dt_time
from typing import Any, Optional

import flet as ft

try:
    from components.layout import make_loading_indicator, make_text, make_theme_toggle_button
    from screens.profile import build_profile_body
    from services.api import ApiError
    from services.i18n import DEFAULT_LANGUAGE, get_strings, infer_time_slots
    from services.logger import clear_debug_logs, get_debug_logs
    from theme import THEME, ThemeTokens
except ImportError:
    from frontend.components.layout import make_loading_indicator, make_text, make_theme_toggle_button
    from frontend.screens.profile import build_profile_body
    from frontend.services.api import ApiError
    from frontend.services.i18n import DEFAULT_LANGUAGE, get_strings, infer_time_slots
    from frontend.services.logger import clear_debug_logs, get_debug_logs
    from frontend.theme import THEME, ThemeTokens


def show_home(
    page: ft.Page,
    *,
    user: dict[str, Any],
    uploaded_photos: Optional[list[dict[str, Any]]] = None,
    extraction_result: Optional[dict[str, Any]] = None,
    today_notifications: Optional[list[dict[str, Any]]] = None,
    missed_today: Optional[list[dict[str, Any]]] = None,
    analytics_data: Optional[dict[str, Any]] = None,
    active_tab: str = "home",
    loading_tabs: Optional[set[str]] = None,
    voice_sync_progress: Optional[tuple[int, int]] = None,
    token: Optional[str] = None,
    tokens: ThemeTokens = THEME,
    on_open_profile: Optional[Callable[[], Any]] = None,
    on_scan_medicine: Optional[Callable[[], Any]] = None,
    on_delete_image: Optional[Callable[[dict[str, Any]], Any]] = None,
    on_analyze_images: Optional[Callable[[], Any]] = None,
    on_mark_missed_taken: Optional[Callable[[list[int]], Any]] = None,
    on_test_slot_reminder: Optional[Callable[[str], Any]] = None,
    on_change_today_time: Optional[Callable[[int, str], Any]] = None,
    on_listen_medicine: Optional[Callable[..., Any]] = None,
    on_delete_medicine: Optional[Callable[[dict[str, Any]], Any]] = None,
    on_select_tab: Optional[Callable[[str], Any]] = None,
    on_profile_saved: Optional[Callable[[dict[str, Any]], Any]] = None,
    on_logout: Optional[Callable[[], Any]] = None,
) -> None:
    """Render top brand navbar, tab body (Home/Gallery/Response/Profile), and 4+1 bottom nav."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography

    language = user.get("language_preference") or DEFAULT_LANGUAGE
    strings = get_strings(language)

    photos_list = uploaded_photos if uploaded_photos is not None else []
    missed_list = missed_today if missed_today is not None else []
    extraction_state: dict[str, Optional[dict[str, Any]]] = {"data": extraction_result}
    current_tab: dict[str, str] = {
        "value": active_tab if active_tab in {"home", "gallery", "dashboard", "response", "profile"} else "home"
    }
    selected_slot: dict[str, Optional[str]] = {"key": None}

    async def _handle_scan_medicine(_e: Any) -> None:
        if on_scan_medicine is not None:
            result = on_scan_medicine()
            if inspect.isawaitable(result):
                await result

    brand_left = ft.Row(
        spacing=s.sm,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Image(
                src="icon.png",
                width=sz.navbar_icon_size,
                height=sz.navbar_icon_size,
                fit=ft.BoxFit.CONTAIN,
            ),
            make_text(
                strings["app_name"],
                tokens=tokens,
                size=t.h3,
                weight=t.weight_bold,
                color=c.text_primary,
            ),
        ],
    )

    navbar = ft.Container(
        bgcolor=c.bg,
        padding=ft.Padding.symmetric(horizontal=s.md, vertical=s.sm),
        border=ft.Border.only(
            bottom=ft.BorderSide(width=sz.border_width, color=c.border)
        ),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=sz.navbar_shadow_blur,
            color=c.shadow,
            offset=ft.Offset(0, sz.navbar_shadow_offset_y),
        ),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.START,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(content=brand_left, expand=True),
                *(
                    [btn]
                    if (btn := make_theme_toggle_button(page, tokens=tokens)) is not None
                    else []
                ),
                ft.IconButton(
                    icon=ft.Icons.BUG_REPORT_OUTLINED,
                    icon_color=c.text_secondary,
                    icon_size=sz.icon_md,
                    on_click=lambda _e: _open_debug_logs(),
                ),
            ],
        ),
    )

    def _open_debug_logs() -> None:
        log_state = {"open": True}
        logs_text = ft.Text(
            "\n".join(get_debug_logs()) or "No logs yet.",
            size=t.caption,
            color=c.text_primary,
            font_family="monospace",
            selectable=True,
        )

        def _refresh_logs_text() -> None:
            logs_text.value = "\n".join(get_debug_logs()) or "No logs yet."

        def _close_logs(_e: Any = None) -> None:
            log_state["open"] = False
            page.pop_dialog()
            page.update()

        def _clear_logs(_e: Any = None) -> None:
            clear_debug_logs()
            _refresh_logs_text()
            page.update()

        async def _poll_logs() -> None:
            while log_state["open"]:
                await asyncio.sleep(1.0)
                if not log_state["open"]:
                    break
                _refresh_logs_text()
                page.update()

        dialog = ft.AlertDialog(
            modal=False,
            bgcolor=c.bg,
            shape=ft.RoundedRectangleBorder(radius=r.lg),
            title=make_text(
                "Debug Logs",
                tokens=tokens,
                size=t.h2,
                weight=t.weight_bold,
                color=c.text_primary,
            ),
            content=ft.Container(
                width=sz.form_max_width,
                height=sz.preview_image_height,
                bgcolor=c.surface,
                border=ft.Border.all(width=sz.border_width, color=c.border),
                border_radius=r.md,
                padding=ft.Padding.all(s.sm),
                content=ft.Column(
                    scroll=ft.ScrollMode.AUTO,
                    controls=[logs_text],
                ),
            ),
            actions=[
                ft.TextButton("Clear", on_click=_clear_logs),
                ft.TextButton("Close", on_click=_close_logs),
            ],
        )
        page.show_dialog(dialog)
        page.run_task(_poll_logs)

    scan_cta = ft.Container(
        width=sz.cta_max_width,
        height=sz.cta_height,
        bgcolor=c.accent_purple,
        border_radius=r.xl,
        padding=ft.Padding.symmetric(horizontal=s.lg, vertical=s.md),
        alignment=ft.Alignment.CENTER,
        ink=True,
        on_click=_handle_scan_medicine if on_scan_medicine is not None else None,
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=sz.navbar_shadow_blur,
            color=c.shadow,
            offset=ft.Offset(0, sz.navbar_shadow_offset_y),
        ),
        content=ft.Column(
            tight=True,
            spacing=s.sm,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    ft.Icons.CAMERA_ALT,
                    size=sz.cta_icon_size,
                    color=c.bg,
                ),
                make_text(
                    strings["scan_medicine_cta"],
                    tokens=tokens,
                    size=t.h2,
                    weight=t.weight_bold,
                    color=c.bg,
                ),
            ],
        ),
    )

    error_text = make_text(
        "",
        tokens=tokens,
        size=t.label,
        weight=t.weight_medium,
        color=c.error,
        visible=False,
    )

    def _open_full_image(img_src: Any) -> None:
        close_size = sz.remove_badge_size + s.sm
        dialog_width = min(page.width or sz.mobile_max_width, sz.mobile_max_width) - 2 * s.sm
        dialog_height = (
            min(page.height - 2 * s.lg, sz.mobile_max_width)
            if page.height
            else sz.mobile_max_width
        )
        close_btn = ft.Container(
            width=close_size,
            height=close_size,
            border_radius=close_size // 2,
            bgcolor=c.text_primary,
            alignment=ft.Alignment.CENTER,
            right=s.sm,
            top=s.sm,
            ink=True,
            on_click=lambda _e: page.pop_dialog(),
            content=ft.Icon(ft.Icons.CLOSE, size=sz.icon_md, color=c.bg),
        )
        dialog = ft.AlertDialog(
            modal=False,
            inset_padding=ft.Padding.all(s.sm),
            content_padding=0,
            bgcolor=c.bg,
            shape=ft.RoundedRectangleBorder(radius=r.lg),
            content=ft.Container(
                width=dialog_width,
                height=dialog_height,
                bgcolor=c.bg,
                border_radius=r.lg,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                content=ft.Stack(
                    fit=ft.StackFit.EXPAND,
                    controls=[
                        ft.Image(
                            src=img_src,
                            left=0,
                            top=0,
                            right=0,
                            bottom=0,
                            fit=ft.BoxFit.CONTAIN,
                            error_content=ft.Icon(
                                ft.Icons.BROKEN_IMAGE,
                                size=sz.cta_icon_size,
                                color=c.text_secondary,
                            ),
                        ),
                        close_btn,
                    ],
                ),
            ),
        )
        page.show_dialog(dialog)

    photo_grid = ft.GridView(
        runs_count=2,
        spacing=s.sm,
        run_spacing=s.sm,
        child_aspect_ratio=1.0,
    )

    analyze_label = make_text(
        strings["analyze_medicines_btn"],
        tokens=tokens,
        size=t.body,
        weight=t.weight_medium,
        color=c.bg,
    )
    analyze_btn = ft.FilledButton(
        content=analyze_label,
        bgcolor=c.accent_purple,
        color=c.bg,
        height=sz.button_height,
        expand=True,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=r.md)),
    )

    body = ft.Container(
        bgcolor=c.bg,
        expand=True,
        alignment=ft.Alignment.CENTER,
        padding=ft.Padding.symmetric(horizontal=s.md),
        content=scan_cta,
    )

    async def _handle_analyze(_e: Any) -> None:
        if on_analyze_images is None or not photos_list:
            return
        error_text.visible = False
        analyze_btn.disabled = True
        analyze_label.value = strings["analyzing_label"]
        page.update()
        try:
            result = on_analyze_images()
            if inspect.isawaitable(result):
                result = await result
            if isinstance(result, dict):
                extraction_state["data"] = result
            current_tab["value"] = "response"
            if on_select_tab is not None:
                sel_res = on_select_tab("response")
                if inspect.isawaitable(sel_res):
                    await sel_res
        except ApiError as exc:
            detail = f"HTTP {exc.status_code}" if exc.status_code else str(exc)
            error_text.value = f"{strings['network_error']} ({detail})"
            error_text.visible = True
        finally:
            analyze_btn.disabled = False
            analyze_label.value = strings["analyze_medicines_btn"]
            _sync_view()
            page.update()

    analyze_btn.on_click = _handle_analyze

    async def _handle_delete_photo(item: dict[str, Any]) -> None:
        error_text.visible = False
        if on_delete_image is not None:
            try:
                result = on_delete_image(item)
                if inspect.isawaitable(result):
                    await result
            except ApiError as exc:
                detail = f"HTTP {exc.status_code}" if exc.status_code else str(exc)
                error_text.value = f"{strings['network_error']} ({detail})"
                error_text.visible = True
                page.update()
                return

        if item in photos_list:
            photos_list.remove(item)
        _sync_view()
        page.update()

    def _build_gallery_tiles() -> list[ft.Control]:
        grid_tiles: list[ft.Control] = []
        for item in photos_list:
            thumb_src = item.get("preview_bytes") or item.get("bytes")
            full_src = item.get("bytes") or thumb_src
            if not thumb_src:
                continue

            thumb_img = ft.Image(
                src=thumb_src,
                left=0,
                top=0,
                right=0,
                bottom=0,
                fit=ft.BoxFit.COVER,
                error_content=ft.Icon(
                    ft.Icons.BROKEN_IMAGE,
                    size=sz.icon_md,
                    color=c.text_secondary,
                ),
            )
            image_tap = ft.Container(
                left=0,
                top=0,
                right=0,
                bottom=0,
                ink=True,
                on_click=lambda _e, src=full_src: _open_full_image(src),
            )
            remove_btn = ft.Container(
                width=sz.remove_badge_size,
                height=sz.remove_badge_size,
                border_radius=sz.remove_badge_size // 2,
                bgcolor=c.text_primary,
                alignment=ft.Alignment.CENTER,
                right=s.xs,
                top=s.xs,
                ink=True,
                on_click=lambda _e, target=item: page.run_task(
                    _handle_delete_photo, target
                ),
                content=ft.Icon(ft.Icons.CLOSE, size=t.caption, color=c.bg),
            )
            grid_tiles.append(
                ft.Container(
                    border_radius=r.md,
                    bgcolor=c.surface,
                    border=ft.Border.all(width=sz.border_width, color=c.border),
                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                    content=ft.Stack(
                        fit=ft.StackFit.EXPAND,
                        controls=[thumb_img, image_tap, remove_btn],
                    ),
                )
            )
        return grid_tiles

    def _build_voice_sync_banner() -> Optional[ft.Control]:
        if voice_sync_progress is None:
            return None
        done, total = voice_sync_progress
        return ft.Container(
            bgcolor=c.surface,
            border=ft.Border.all(width=sz.border_width, color=c.border),
            border_radius=r.md,
            padding=ft.Padding.symmetric(horizontal=s.md, vertical=s.sm),
            content=ft.Row(
                spacing=s.sm,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.ProgressRing(
                        width=sz.icon_md,
                        height=sz.icon_md,
                        stroke_width=2,
                        color=c.accent_purple,
                    ),
                    ft.Container(
                        expand=True,
                        content=make_text(
                            strings["voice_generating_notice"].format(
                                done=done, total=total
                            ),
                            tokens=tokens,
                            size=t.caption,
                            color=c.text_secondary,
                        ),
                    ),
                ],
            ),
        )

    def _build_response_cards() -> ft.Control:
        data = extraction_state["data"]
        if data is None:
            if "response" in (loading_tabs or set()):
                return ft.Container(
                    expand=True,
                    alignment=ft.Alignment.CENTER,
                    content=ft.ProgressRing(color=c.accent_purple),
                )
            return ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                padding=ft.Padding.symmetric(horizontal=s.lg),
                content=make_text(
                    strings["no_response_hint"],
                    tokens=tokens,
                    size=t.body,
                    color=c.text_secondary,
                ),
            )

        medicines = data.get("medicines") or []
        if not medicines:
            return ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                padding=ft.Padding.symmetric(horizontal=s.lg),
                content=make_text(
                    strings["no_medicines_found"],
                    tokens=tokens,
                    size=t.body,
                    color=c.text_secondary,
                ),
            )

        photo_by_id = {
            p["id"]: p for p in photos_list if p.get("id") is not None
        }
        field_specs = (
            ("color", "med_color_label"),
            ("purpose", "med_purpose_label"),
            ("when_to_take", "med_when_to_take_label"),
            ("food_instruction", "med_food_label"),
            ("dosage", "med_dosage_label"),
            ("duration", "med_duration_label"),
            ("when_not_to_take", "med_when_not_to_take_label"),
        )

        def _make_kv_row(
            key_text: str,
            value_text: str,
            *,
            value_color: str = c.text_primary,
            value_weight: ft.FontWeight = t.weight_regular,
            show_bottom_divider: bool = True,
        ) -> ft.Container:
            return ft.Container(
                padding=ft.Padding.symmetric(vertical=s.xs),
                border=(
                    ft.Border.only(
                        bottom=ft.BorderSide(width=sz.border_width, color=c.surface)
                    )
                    if show_bottom_divider
                    else None
                ),
                content=ft.Row(
                    spacing=s.md,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Container(
                            expand=4,
                            content=make_text(
                                key_text,
                                tokens=tokens,
                                size=t.label,
                                weight=t.weight_semibold,
                                color=c.text_secondary,
                            ),
                        ),
                        ft.Container(
                            expand=6,
                            content=make_text(
                                value_text,
                                tokens=tokens,
                                size=t.label,
                                weight=value_weight,
                                color=value_color,
                            ),
                        ),
                    ],
                ),
            )

        def _resolve_slots_for_medicine(med: dict[str, Any]) -> list[str]:
            raw_slots = med.get("time_slots") or []
            valid = [
                slot
                for slot in dict.fromkeys(str(x).strip().lower() for x in raw_slots)
                if slot in {"morning", "afternoon", "evening"}
            ]
            return valid or infer_time_slots(med.get("when_to_take"))

        def _make_cover_tile(thumb_src: Any) -> ft.Control:
            return ft.Container(
                expand=True,
                bgcolor=c.surface,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                content=ft.Stack(
                    fit=ft.StackFit.EXPAND,
                    controls=[
                        ft.Image(
                            src=thumb_src,
                            left=0,
                            top=0,
                            right=0,
                            bottom=0,
                            fit=ft.BoxFit.COVER,
                            error_content=ft.Icon(
                                ft.Icons.BROKEN_IMAGE,
                                size=sz.icon_md,
                                color=c.text_secondary,
                            ),
                        )
                    ],
                ),
            )

        def _build_slot_collage(slot_meds: list[dict[str, Any]]) -> Optional[ft.Control]:
            seen_ids: list[int] = []
            thumb_sources: list[Any] = []
            for med in slot_meds:
                for img_id in med.get("image_ids") or []:
                    if img_id in seen_ids:
                        continue
                    photo = photo_by_id.get(img_id)
                    if not photo:
                        continue
                    src = photo.get("preview_bytes") or photo.get("bytes")
                    if src:
                        seen_ids.append(img_id)
                        thumb_sources.append(src)
                    if len(thumb_sources) == 4:
                        break
                if len(thumb_sources) == 4:
                    break

            if not thumb_sources:
                return None

            if len(thumb_sources) == 1:
                inner: ft.Control = _make_cover_tile(thumb_sources[0])
            elif len(thumb_sources) == 2:
                inner = ft.Row(
                    spacing=s.xxs,
                    expand=True,
                    controls=[
                        _make_cover_tile(thumb_sources[0]),
                        _make_cover_tile(thumb_sources[1]),
                    ],
                )
            else:
                tile_3 = (
                    _make_cover_tile(thumb_sources[3])
                    if len(thumb_sources) >= 4
                    else ft.Container(expand=True, bgcolor=c.surface)
                )
                inner = ft.Column(
                    spacing=s.xxs,
                    expand=True,
                    controls=[
                        ft.Row(
                            spacing=s.xxs,
                            expand=True,
                            controls=[
                                _make_cover_tile(thumb_sources[0]),
                                _make_cover_tile(thumb_sources[1]),
                            ],
                        ),
                        ft.Row(
                            spacing=s.xxs,
                            expand=True,
                            controls=[
                                _make_cover_tile(thumb_sources[2]),
                                tile_3,
                            ],
                        ),
                    ],
                )

            return ft.Container(
                width=sz.thumb_size,
                height=sz.thumb_size,
                border_radius=r.md,
                bgcolor=c.surface,
                border=ft.Border.all(width=sz.border_width, color=c.border),
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                content=inner,
            )

        def _is_overdue_pending(notif: dict[str, Any]) -> bool:
            if notif.get("status") != "pending":
                return False
            sched_str = str(notif.get("scheduled_time") or "").strip().upper()
            try:
                sched_time = datetime.strptime(sched_str, "%I:%M %p").time()
            except ValueError:
                return False
            now_dt = datetime.now()
            sched_dt = datetime.combine(now_dt.date(), sched_time)
            return (now_dt - sched_dt).total_seconds() > 180

        def _resolve_today_status(med_id: Optional[Any], slot_key: Optional[str]) -> str:
            items = today_notifications or []
            matched = [
                n
                for n in items
                if (med_id is None or n.get("medicine_id") == med_id)
                and (not slot_key or n.get("time_slot") == slot_key)
            ]
            if not matched:
                return "pending"
            statuses = [n.get("status") for n in matched]
            if all(st == "taken" for st in statuses):
                return "taken"
            if any(st == "not_taken" for st in statuses) or any(
                _is_overdue_pending(n) for n in matched
            ):
                return "not_taken"
            return "pending"

        def _format_today_status(status_val: str) -> tuple[str, str]:
            if status_val == "taken":
                return strings["today_status_completed"], c.success
            if status_val == "not_taken":
                return strings["not_taken_btn"], c.error
            return strings["today_status_pending"], c.warning

        def _localized_med_value(med: dict[str, Any], key: str) -> Any:
            loc_map = med.get("localized_fields") or {}
            if isinstance(loc_map, dict):
                lang_entry = loc_map.get(language) or {}
                if isinstance(lang_entry, dict) and lang_entry.get(key):
                    return lang_entry[key]
            return med.get(key)

        def _build_medicine_detail_card(
            med: dict[str, Any],
            *,
            slot_key: Optional[str] = None,
            slot_label: Optional[str] = None,
            meal_time: Optional[str] = None,
        ) -> ft.Container:
            card_controls: list[ft.Control] = []
            title_parts = [med.get("name") or "—"]
            if med.get("strength"):
                title_parts.append(str(med["strength"]))

            title_control = make_text(
                " · ".join(title_parts),
                tokens=tokens,
                size=t.h3,
                weight=t.weight_bold,
                color=c.text_primary,
            )
            if (on_listen_medicine is not None or on_delete_medicine is not None) and med.get("id") is not None:
                action_controls: list[ft.Control] = [
                    ft.Container(content=title_control, expand=True),
                ]
                if on_listen_medicine is not None:
                    action_controls.append(
                        ft.OutlinedButton(
                            content=strings["voice_play_btn"],
                            icon=ft.Icons.VOLUME_UP,
                            style=ft.ButtonStyle(
                                color=c.accent_purple,
                                side=ft.BorderSide(1, c.accent_purple),
                            ),
                            on_click=lambda _e, m=med, sk=slot_key: page.run_task(
                                on_listen_medicine, m, sk
                            ),
                        )
                    )
                if on_delete_medicine is not None:
                    action_controls.append(
                        ft.IconButton(
                            icon=ft.Icons.DELETE_OUTLINE,
                            icon_color=c.error,
                            icon_size=sz.icon_md,
                            on_click=lambda _e, m=med: page.run_task(
                                on_delete_medicine, m
                            ),
                        )
                    )
                card_controls.append(
                    ft.Row(
                        controls=action_controls,
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=s.sm,
                    )
                )
            else:
                card_controls.append(title_control)

            linked_thumbs: list[ft.Control] = []
            for img_id in dict.fromkeys(med.get("image_ids") or []):
                linked_photo = photo_by_id.get(img_id)
                if not linked_photo:
                    continue
                thumb_src = linked_photo.get("preview_bytes") or linked_photo.get("bytes")
                full_src = linked_photo.get("bytes") or thumb_src
                if not thumb_src:
                    continue
                linked_thumbs.append(
                    ft.Container(
                        width=sz.thumb_size,
                        height=sz.thumb_size,
                        border_radius=r.md,
                        bgcolor=c.surface,
                        border=ft.Border.all(width=sz.border_width, color=c.border),
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        ink=True,
                        on_click=lambda _e, src=full_src: _open_full_image(src),
                        content=ft.Stack(
                            fit=ft.StackFit.EXPAND,
                            controls=[
                                ft.Image(
                                    src=thumb_src,
                                    left=0,
                                    top=0,
                                    right=0,
                                    bottom=0,
                                    fit=ft.BoxFit.COVER,
                                    error_content=ft.Icon(
                                        ft.Icons.BROKEN_IMAGE,
                                        size=sz.icon_md,
                                        color=c.text_secondary,
                                    ),
                                )
                            ],
                        ),
                    )
                )

            if linked_thumbs:
                card_controls.append(
                    ft.Row(wrap=True, spacing=s.sm, run_spacing=s.sm, controls=linked_thumbs)
                )

            today_notif = next(
                (
                    n
                    for n in (today_notifications or [])
                    if n.get("medicine_id") == med.get("id")
                    and (not slot_key or n.get("time_slot") == slot_key)
                ),
                None,
            )
            effective_time = (
                today_notif.get("scheduled_time")
                if today_notif and today_notif.get("scheduled_time")
                else meal_time
            )

            kv_rows: list[ft.Control] = [
                ft.Divider(height=sz.border_width, color=c.border)
            ]
            for key, label_key in field_specs:
                if (
                    key == "when_to_take"
                    and slot_key in {"morning", "afternoon", "evening"}
                    and slot_label
                ):
                    val = f"{slot_label} {effective_time}".strip() if effective_time else slot_label
                else:
                    val = _localized_med_value(med, key)
                if not val:
                    continue
                kv_rows.append(_make_kv_row(strings[label_key], str(val)))

            today_label, today_color = _format_today_status(
                _resolve_today_status(med.get("id"), slot_key)
            )
            kv_rows.append(
                _make_kv_row(
                    strings["today_status_label"],
                    today_label,
                    value_color=today_color,
                    value_weight=t.weight_medium,
                    show_bottom_divider=False,
                )
            )
            card_controls.append(
                ft.Column(
                    tight=True,
                    spacing=0,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=kv_rows,
                )
            )

            if today_notif is not None and on_change_today_time is not None:
                notif_id = int(today_notif["id"])

                def _open_time_picker(
                    _e: Any,
                    nid: int = notif_id,
                    cur_time: str = str(effective_time or ""),
                ) -> None:
                    initial_t = dt_time(8, 0)
                    try:
                        initial_t = datetime.strptime(cur_time.strip().upper(), "%I:%M %p").time()
                    except ValueError:
                        pass

                    async def _on_time_picked(ev: Any) -> None:
                        picked = ev.control.value
                        if picked is None:
                            return
                        formatted = datetime.combine(datetime.today(), picked).strftime("%I:%M %p")
                        res = on_change_today_time(nid, formatted)
                        if inspect.isawaitable(res):
                            await res

                    tp = ft.TimePicker(value=initial_t, on_change=_on_time_picked)
                    page.show_dialog(tp)

                card_controls.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.END,
                        controls=[
                            ft.OutlinedButton(
                                icon=ft.Icons.SCHEDULE,
                                icon_color=c.accent_purple,
                                content=make_text(
                                    strings["change_time_btn"],
                                    tokens=tokens,
                                    size=t.caption,
                                    weight=t.weight_medium,
                                    color=c.accent_purple,
                                ),
                                style=ft.ButtonStyle(
                                    side=ft.BorderSide(width=sz.border_width, color=c.border),
                                    shape=ft.RoundedRectangleBorder(radius=r.md),
                                ),
                                on_click=_open_time_picker,
                            )
                        ],
                    )
                )

            return ft.Container(
                bgcolor=c.bg,
                border=ft.Border.all(width=sz.border_width, color=c.border),
                border_radius=r.lg,
                padding=ft.Padding.all(s.md),
                content=ft.Column(
                    tight=True,
                    spacing=s.sm,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=card_controls,
                ),
            )

        def _select_slot(slot_key: Optional[str]) -> None:
            selected_slot["key"] = slot_key
            _sync_view()
            page.update()

        slot_buckets: dict[str, list[dict[str, Any]]] = {
            "morning": [],
            "afternoon": [],
            "evening": [],
            "unscheduled": [],
        }
        for med in medicines:
            for slot_key in _resolve_slots_for_medicine(med):
                if med not in slot_buckets[slot_key]:
                    slot_buckets[slot_key].append(med)

        slot_defs = (
            ("morning", "slot_morning", ft.Icons.WB_SUNNY_OUTLINED, user.get("breakfast_time")),
            ("afternoon", "slot_afternoon", ft.Icons.LIGHT_MODE_OUTLINED, user.get("lunch_time")),
            ("evening", "slot_evening", ft.Icons.NIGHTLIGHT_ROUND, user.get("dinner_time")),
            ("unscheduled", "slot_unscheduled", ft.Icons.MEDICATION_OUTLINED, None),
        )

        active_slot_key = selected_slot["key"]
        if active_slot_key and slot_buckets.get(active_slot_key):
            slot_meta = next(
                (item for item in slot_defs if item[0] == active_slot_key),
                None,
            )
            if slot_meta is not None:
                _, title_key, slot_icon, _meal_time = slot_meta
                header_controls: list[ft.Control] = [
                    ft.IconButton(
                        icon=ft.Icons.ARROW_BACK,
                        icon_color=c.text_primary,
                        icon_size=sz.icon_md,
                        on_click=lambda _e: _select_slot(None),
                    ),
                    ft.Icon(slot_icon, size=sz.icon_md, color=c.accent_purple),
                    ft.Container(
                        expand=True,
                        content=make_text(
                            strings[title_key],
                            tokens=tokens,
                            size=t.h2,
                            weight=t.weight_bold,
                            color=c.text_primary,
                        ),
                    ),
                ]
                if on_test_slot_reminder is not None:
                    header_controls.append(
                        ft.OutlinedButton(
                            icon=ft.Icons.NOTIFICATIONS_ACTIVE_OUTLINED,
                            icon_color=c.accent_purple,
                            content=make_text(
                                strings["test_reminder_btn"],
                                tokens=tokens,
                                size=t.caption,
                                weight=t.weight_medium,
                                color=c.accent_purple,
                            ),
                            style=ft.ButtonStyle(
                                color=c.accent_purple,
                                side=ft.BorderSide(
                                    width=sz.border_width, color=c.accent_purple
                                ),
                                shape=ft.RoundedRectangleBorder(radius=r.md),
                            ),
                            on_click=lambda _e, sk=active_slot_key: page.run_task(
                                on_test_slot_reminder, sk
                            ),
                        )
                    )
                header = ft.Row(
                    spacing=s.xs,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=header_controls,
                )
                detail_controls: list[ft.Control] = [
                    header,
                    *[
                        _build_medicine_detail_card(
                            med,
                            slot_key=active_slot_key,
                            slot_label=strings[title_key],
                            meal_time=_meal_time,
                        )
                        for med in slot_buckets[active_slot_key]
                    ],
                ]
                sync_banner = _build_voice_sync_banner()
                if sync_banner is not None:
                    detail_controls.append(sync_banner)
                return ft.Column(
                    scroll=ft.ScrollMode.AUTO,
                    spacing=s.md,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=detail_controls,
                )

        cards: list[ft.Control] = []
        for slot_key, title_key, slot_icon, meal_time in slot_defs:
            slot_meds = slot_buckets[slot_key]
            if not slot_meds:
                continue

            slot_title = strings[title_key]
            med_names = ", ".join(
                f"{m.get('name') or '—'} ({m['strength']})"
                if m.get("strength")
                else (m.get("name") or "—")
                for m in slot_meds
            )
            if slot_key == "unscheduled":
                brief_timing = next(
                    (
                        str(_localized_med_value(m, "when_to_take"))
                        for m in slot_meds
                        if _localized_med_value(m, "when_to_take")
                    ),
                    "",
                )
            else:
                brief_timing = meal_time or ""

            info_controls: list[ft.Control] = [
                ft.Row(
                    spacing=s.xs,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(slot_icon, size=sz.icon_md, color=c.accent_purple),
                        make_text(
                            slot_title,
                            tokens=tokens,
                            size=t.h3,
                            weight=t.weight_bold,
                            color=c.text_primary,
                        ),
                    ],
                ),
                make_text(
                    strings["slot_medicines_count"].format(count=len(slot_meds)),
                    tokens=tokens,
                    size=t.label,
                    weight=t.weight_semibold,
                    color=c.accent_purple,
                ),
                make_text(
                    med_names,
                    tokens=tokens,
                    size=t.label,
                    color=c.text_primary,
                ),
            ]
            if brief_timing:
                info_controls.append(
                    make_text(
                        brief_timing,
                        tokens=tokens,
                        size=t.caption,
                        color=c.text_secondary,
                    )
                )
            if slot_key != "unscheduled":
                slot_today_label, slot_today_color = _format_today_status(
                    _resolve_today_status(None, slot_key)
                )
                info_controls.append(
                    make_text(
                        f"{strings['today_status_label']}: {slot_today_label}",
                        tokens=tokens,
                        size=t.caption,
                        weight=t.weight_semibold,
                        color=slot_today_color,
                    )
                )

            row_controls: list[ft.Control] = [
                ft.Container(
                    expand=True,
                    content=ft.Column(
                        tight=True,
                        spacing=s.xs,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=info_controls,
                    ),
                )
            ]
            collage = _build_slot_collage(slot_meds)
            if collage is not None:
                row_controls.append(collage)
            row_controls.append(
                ft.Icon(
                    ft.Icons.CHEVRON_RIGHT,
                    size=sz.icon_md,
                    color=c.text_secondary,
                )
            )

            cards.append(
                ft.Container(
                    bgcolor=c.bg,
                    border=ft.Border.all(width=sz.border_width, color=c.border),
                    border_radius=r.lg,
                    padding=ft.Padding.all(s.md),
                    ink=True,
                    on_click=lambda _e, sk=slot_key: _select_slot(sk),
                    content=ft.Row(
                        spacing=s.sm,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=row_controls,
                    ),
                )
            )

        sync_banner = _build_voice_sync_banner()
        if sync_banner is not None:
            cards.append(sync_banner)

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=s.md,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=cards,
        )

    nav_defs = (
        ("home", ft.Icons.HOME_OUTLINED, ft.Icons.HOME, strings["nav_home"]),
        ("gallery", ft.Icons.PHOTO_LIBRARY_OUTLINED, ft.Icons.PHOTO_LIBRARY, strings["nav_gallery"]),
        ("dashboard", ft.Icons.ANALYTICS_OUTLINED, ft.Icons.ANALYTICS, strings["nav_dashboard"]),
        ("response", ft.Icons.DESCRIPTION_OUTLINED, ft.Icons.DESCRIPTION, strings["nav_response"]),
        ("profile", ft.Icons.PERSON_OUTLINE, ft.Icons.PERSON, strings["nav_profile"]),
    )
    nav_widgets: dict[str, tuple[ft.Icon, ft.Text]] = {}

    async def _handle_tab_click(tab_key: str) -> None:
        if tab_key == "profile" and on_select_tab is None and on_open_profile is not None:
            result = on_open_profile()
            if inspect.isawaitable(result):
                await result
            return
        current_tab["value"] = tab_key
        selected_slot["key"] = None
        if on_select_tab is not None:
            result = on_select_tab(tab_key)
            if inspect.isawaitable(result):
                await result
        _sync_view()
        page.update()

    def _make_tab_item(
        tab_key: str,
        icon_default: Any,
        label: str,
    ) -> ft.Container:
        icon_ctrl = ft.Icon(icon_default, size=sz.nav_icon_size, color=c.text_secondary)
        label_ctrl = make_text(
            label,
            tokens=tokens,
            size=t.caption,
            weight=t.weight_medium,
            color=c.text_secondary,
        )
        nav_widgets[tab_key] = (icon_ctrl, label_ctrl)
        return ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(vertical=s.xs),
            alignment=ft.Alignment.CENTER,
            ink=True,
            on_click=lambda _e, key=tab_key: page.run_task(_handle_tab_click, key),
            content=ft.Column(
                tight=True,
                spacing=s.xxs,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[icon_ctrl, label_ctrl],
            ),
        )

    bottom_nav = ft.Container(
        bgcolor=c.bg,
        padding=ft.Padding.symmetric(horizontal=s.sm, vertical=s.xs),
        border=ft.Border.only(
            top=ft.BorderSide(width=sz.border_width, color=c.border)
        ),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=sz.navbar_shadow_blur,
            color=c.shadow,
            offset=ft.Offset(0, -sz.navbar_shadow_offset_y),
        ),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_AROUND,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                _make_tab_item("home", ft.Icons.HOME_OUTLINED, strings["nav_home"]),
                _make_tab_item("gallery", ft.Icons.PHOTO_LIBRARY_OUTLINED, strings["nav_gallery"]),
                _make_tab_item("dashboard", ft.Icons.ANALYTICS_OUTLINED, strings["nav_dashboard"]),
                _make_tab_item("response", ft.Icons.DESCRIPTION_OUTLINED, strings["nav_response"]),
                _make_tab_item("profile", ft.Icons.PERSON_OUTLINE, strings["nav_profile"]),
            ],
        ),
    )

    def _build_dashboard_view() -> ft.Control:
        data = analytics_data or {}
        month_label = str(data.get("month") or "")
        total_sched = int(data.get("total_scheduled") or 0)
        taken_cnt = int(data.get("taken_count") or 0)
        missed_cnt = int(data.get("not_taken_count") or 0)
        pending_cnt = int(data.get("pending_count") or 0)
        adh_pct = int(data.get("adherence_pct") or 0)

        ever_total = int(data.get("ever_total") or 0)
        ever_taken = int(data.get("ever_taken") or 0)
        ever_missed = int(data.get("ever_not_taken") or 0)
        ever_pct = int(data.get("ever_adherence_pct") or 0)

        def _pct_color(pct: int) -> str:
            if pct >= 80:
                return c.success
            if pct >= 50:
                return c.warning
            return c.error

        if total_sched == 0 and ever_total == 0:
            return ft.Container(
                bgcolor=c.surface,
                border_radius=r.xl,
                border=ft.Border.all(width=sz.border_width, color=c.border),
                padding=ft.Padding.all(s.xl),
                alignment=ft.Alignment.CENTER,
                content=ft.Column(
                    tight=True,
                    spacing=s.md,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=sz.profile_avatar_size,
                            height=sz.profile_avatar_size,
                            border_radius=sz.profile_avatar_size // 2,
                            bgcolor=c.bg,
                            border=ft.Border.all(width=sz.border_width, color=c.border),
                            alignment=ft.Alignment.CENTER,
                            content=ft.Icon(
                                ft.Icons.ANALYTICS_OUTLINED,
                                size=sz.cta_icon_size,
                                color=c.accent_purple,
                            ),
                        ),
                        make_text(
                            strings["dash_title"],
                            tokens=tokens,
                            size=t.h2,
                            weight=t.weight_semibold,
                            color=c.text_primary,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        make_text(
                            strings["dash_empty"],
                            tokens=tokens,
                            size=t.body,
                            color=c.text_secondary,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                ),
            )

        def _stat_pill(label: str, value: int, color: str, icon_name: Any) -> ft.Container:
            return ft.Container(
                expand=True,
                bgcolor=c.bg,
                border_radius=r.md,
                border=ft.Border.all(width=sz.border_width, color=c.border),
                padding=ft.Padding.symmetric(horizontal=s.sm, vertical=s.sm),
                content=ft.Column(
                    tight=True,
                    spacing=s.xs,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(icon_name, size=sz.icon_md, color=color),
                        make_text(
                            str(value),
                            tokens=tokens,
                            size=t.h2,
                            weight=t.weight_bold,
                            color=color,
                        ),
                        make_text(
                            label,
                            tokens=tokens,
                            size=t.caption,
                            color=c.text_secondary,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                ),
            )

        hero_color = _pct_color(adh_pct)
        ring_size = sz.cta_height
        month_ring = ft.Container(
            width=ring_size,
            height=ring_size,
            alignment=ft.Alignment.CENTER,
            content=ft.Stack(
                width=ring_size,
                height=ring_size,
                alignment=ft.Alignment.CENTER,
                controls=[
                    ft.ProgressRing(
                        value=1.0,
                        width=ring_size,
                        height=ring_size,
                        stroke_width=s.sm,
                        color=c.border,
                    ),
                    ft.ProgressRing(
                        value=max(0.0, min(1.0, adh_pct / 100.0)),
                        width=ring_size,
                        height=ring_size,
                        stroke_width=s.sm,
                        color=hero_color,
                    ),
                    ft.Column(
                        tight=True,
                        spacing=s.xxs,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            make_text(
                                f"{adh_pct}%",
                                tokens=tokens,
                                size=t.h1,
                                weight=t.weight_bold,
                                color=hero_color,
                            ),
                            make_text(
                                strings["dash_adherence_rate"],
                                tokens=tokens,
                                size=t.caption,
                                color=c.text_secondary,
                            ),
                        ],
                    ),
                ],
            ),
        )

        month_card = ft.Container(
            bgcolor=c.surface,
            border_radius=r.xl,
            border=ft.Border.all(width=sz.border_width, color=c.border),
            padding=ft.Padding.all(s.md),
            shadow=ft.BoxShadow(
                spread_radius=0,
                blur_radius=sz.navbar_shadow_blur,
                color=c.shadow,
                offset=ft.Offset(0, sz.navbar_shadow_offset_y),
            ),
            content=ft.Column(
                tight=True,
                spacing=s.md,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                tight=True,
                                spacing=s.xs,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(
                                        ft.Icons.CALENDAR_MONTH_ROUNDED,
                                        size=sz.icon_md,
                                        color=c.accent_purple,
                                    ),
                                    make_text(
                                        strings["dash_this_month"],
                                        tokens=tokens,
                                        size=t.h3,
                                        weight=t.weight_semibold,
                                        color=c.text_primary,
                                    ),
                                ],
                            ),
                            ft.Container(
                                bgcolor=c.bg,
                                border_radius=r.lg,
                                border=ft.Border.all(width=sz.border_width, color=c.border),
                                padding=ft.Padding.symmetric(horizontal=s.sm, vertical=s.xs),
                                content=make_text(
                                    month_label or "—",
                                    tokens=tokens,
                                    size=t.caption,
                                    weight=t.weight_medium,
                                    color=c.accent_purple,
                                ),
                            ),
                        ],
                    ),
                    month_ring,
                    ft.Row(
                        spacing=s.sm,
                        controls=[
                            _stat_pill(
                                strings["dash_taken"],
                                taken_cnt,
                                c.success,
                                ft.Icons.CHECK_CIRCLE_ROUNDED,
                            ),
                            _stat_pill(
                                strings["dash_missed"],
                                missed_cnt,
                                c.error,
                                ft.Icons.CANCEL_ROUNDED,
                            ),
                            _stat_pill(
                                strings["dash_pending"],
                                pending_cnt,
                                c.warning,
                                ft.Icons.SCHEDULE_ROUNDED,
                            ),
                        ],
                    ),
                ],
            ),
        )

        ever_color = _pct_color(ever_pct)
        ever_card = ft.Container(
            bgcolor=c.surface,
            border_radius=r.lg,
            border=ft.Border.all(width=sz.border_width, color=c.border),
            padding=ft.Padding.all(s.md),
            content=ft.Column(
                tight=True,
                spacing=s.sm,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                tight=True,
                                spacing=s.xs,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(
                                        ft.Icons.TRENDING_UP_ROUNDED,
                                        size=sz.icon_md,
                                        color=c.accent_blue,
                                    ),
                                    make_text(
                                        strings["dash_overall_ever"],
                                        tokens=tokens,
                                        size=t.h3,
                                        weight=t.weight_semibold,
                                        color=c.text_primary,
                                    ),
                                ],
                            ),
                            ft.Container(
                                bgcolor=c.bg,
                                border_radius=r.md,
                                border=ft.Border.all(width=sz.border_width, color=ever_color),
                                padding=ft.Padding.symmetric(horizontal=s.sm, vertical=s.xxs),
                                content=make_text(
                                    f"{ever_pct}%",
                                    tokens=tokens,
                                    size=t.label,
                                    weight=t.weight_bold,
                                    color=ever_color,
                                ),
                            ),
                        ],
                    ),
                    ft.ProgressBar(
                        value=max(0.0, min(1.0, ever_pct / 100.0)),
                        color=ever_color,
                        bgcolor=c.border,
                    ),
                    ft.Row(
                        spacing=s.sm,
                        controls=[
                            _stat_pill(
                                strings["dash_taken"],
                                ever_taken,
                                c.success,
                                ft.Icons.CHECK_CIRCLE_OUTLINE,
                            ),
                            _stat_pill(
                                strings["dash_missed"],
                                ever_missed,
                                c.error,
                                ft.Icons.HIGHLIGHT_OFF_ROUNDED,
                            ),
                            _stat_pill(
                                strings["dash_total"],
                                ever_total,
                                c.accent_blue,
                                ft.Icons.MEDICATION_OUTLINED,
                            ),
                        ],
                    ),
                ],
            ),
        )

        sections: list[ft.Control] = [
            make_text(
                strings["dash_title"],
                tokens=tokens,
                size=t.h2,
                weight=t.weight_bold,
                color=c.text_primary,
            ),
            month_card,
            ever_card,
        ]

        by_day = data.get("by_day") or []
        if by_day:
            chart_days = list(reversed(by_day[:7]))
            max_day_total = max((int(d.get("total") or 0) for d in chart_days), default=1) or 1
            bar_max_h = sz.header_logo_size
            day_cols: list[ft.Control] = []
            for d in chart_days:
                d_str = str(d.get("date") or "")
                short_date = d_str[5:] if len(d_str) >= 10 else d_str
                d_taken = int(d.get("taken") or 0)
                d_missed = int(d.get("not_taken") or 0)
                d_total = int(d.get("total") or 0)
                taken_h = int(round((d_taken / max_day_total) * bar_max_h)) if d_taken > 0 else 0
                missed_h = int(round((d_missed / max_day_total) * bar_max_h)) if d_missed > 0 else 0
                empty_h = max(0, bar_max_h - taken_h - missed_h)
                day_cols.append(
                    ft.Column(
                        expand=True,
                        tight=True,
                        spacing=s.xs,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            make_text(
                                f"{d_taken}/{d_total}",
                                tokens=tokens,
                                size=t.caption,
                                weight=t.weight_medium,
                                color=c.text_secondary,
                            ),
                            ft.Container(
                                width=s.md,
                                height=bar_max_h,
                                border_radius=r.sm,
                                bgcolor=c.bg,
                                border=ft.Border.all(width=sz.border_width, color=c.border),
                                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                content=ft.Column(
                                    spacing=0,
                                    controls=[
                                        ft.Container(height=empty_h),
                                        ft.Container(height=missed_h, bgcolor=c.error),
                                        ft.Container(height=taken_h, bgcolor=c.success),
                                    ],
                                ),
                            ),
                            make_text(
                                short_date,
                                tokens=tokens,
                                size=t.caption,
                                color=c.text_primary,
                            ),
                        ],
                    )
                )
            sections.append(
                ft.Container(
                    bgcolor=c.surface,
                    border_radius=r.lg,
                    border=ft.Border.all(width=sz.border_width, color=c.border),
                    padding=ft.Padding.all(s.md),
                    content=ft.Column(
                        tight=True,
                        spacing=s.sm,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    make_text(
                                        strings["dash_recent_days"],
                                        tokens=tokens,
                                        size=t.h3,
                                        weight=t.weight_semibold,
                                        color=c.text_primary,
                                    ),
                                    ft.Row(
                                        tight=True,
                                        spacing=s.sm,
                                        controls=[
                                            make_text(
                                                f"● {strings['dash_taken']}",
                                                tokens=tokens,
                                                size=t.caption,
                                                color=c.success,
                                            ),
                                            make_text(
                                                f"● {strings['dash_missed']}",
                                                tokens=tokens,
                                                size=t.caption,
                                                color=c.error,
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_AROUND,
                                vertical_alignment=ft.CrossAxisAlignment.END,
                                controls=day_cols,
                            ),
                        ],
                    ),
                )
            )

        by_med = data.get("by_medicine") or []
        if by_med:
            med_rows: list[ft.Control] = []
            for m in by_med:
                m_name = str(m.get("medicine_name") or "")
                m_str = f" ({m['strength']})" if m.get("strength") else ""
                m_taken = int(m.get("taken") or 0)
                m_total = int(m.get("total") or 0)
                m_pct = int(m.get("adherence_pct") or 0)
                m_color = _pct_color(m_pct)
                med_rows.append(
                    ft.Container(
                        bgcolor=c.bg,
                        border_radius=r.md,
                        border=ft.Border.all(width=sz.border_width, color=c.border),
                        padding=ft.Padding.all(s.sm),
                        content=ft.Column(
                            tight=True,
                            spacing=s.xs,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    controls=[
                                        ft.Row(
                                            expand=True,
                                            spacing=s.xs,
                                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                            controls=[
                                                ft.Icon(
                                                    ft.Icons.MEDICATION_ROUNDED,
                                                    size=sz.icon_md,
                                                    color=c.accent_purple,
                                                ),
                                                make_text(
                                                    f"{m_name}{m_str}",
                                                    tokens=tokens,
                                                    size=t.body,
                                                    weight=t.weight_medium,
                                                    color=c.text_primary,
                                                    expand=True,
                                                ),
                                            ],
                                        ),
                                        ft.Container(
                                            bgcolor=c.surface,
                                            border_radius=r.sm,
                                            padding=ft.Padding.symmetric(
                                                horizontal=s.sm, vertical=s.xxs
                                            ),
                                            content=make_text(
                                                f"{m_taken}/{m_total} · {m_pct}%",
                                                tokens=tokens,
                                                size=t.caption,
                                                weight=t.weight_semibold,
                                                color=m_color,
                                            ),
                                        ),
                                    ],
                                ),
                                ft.ProgressBar(
                                    value=max(0.0, min(1.0, m_pct / 100.0)),
                                    color=m_color,
                                    bgcolor=c.border,
                                ),
                            ],
                        ),
                    )
                )
            sections.append(
                ft.Container(
                    bgcolor=c.surface,
                    border_radius=r.lg,
                    border=ft.Border.all(width=sz.border_width, color=c.border),
                    padding=ft.Padding.all(s.md),
                    content=ft.Column(
                        tight=True,
                        spacing=s.sm,
                        controls=[
                            make_text(
                                strings["dash_by_medicine"],
                                tokens=tokens,
                                size=t.h3,
                                weight=t.weight_semibold,
                                color=c.text_primary,
                            ),
                            *med_rows,
                        ],
                    ),
                )
            )

        return ft.Column(
            scroll=ft.ScrollMode.AUTO,
            tight=True,
            spacing=s.md,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=sections,
        )

    async def _handle_mark_missed_taken(item: dict[str, Any]) -> None:
        notif_id = item.get("id")
        if on_mark_missed_taken is not None and notif_id is not None:
            try:
                res = on_mark_missed_taken([int(notif_id)])
                if inspect.isawaitable(res):
                    await res
            except ApiError as exc:
                detail = f"HTTP {exc.status_code}" if exc.status_code else str(exc)
                error_text.value = f"{strings['network_error']} ({detail})"
                error_text.visible = True
                page.update()
                return
        if item in missed_list:
            missed_list.remove(item)
        _sync_view()
        page.update()

    def _effective_missed_items() -> list[dict[str, Any]]:
        by_id: dict[Any, dict[str, Any]] = {}
        ordered: list[dict[str, Any]] = []
        for item in missed_list:
            nid = item.get("id")
            if nid is not None and nid in by_id:
                continue
            if nid is not None:
                by_id[nid] = item
            ordered.append(item)
        now_dt = datetime.now()
        for item in today_notifications or []:
            if item.get("status") != "pending":
                continue
            nid = item.get("id")
            if nid is not None and nid in by_id:
                continue
            sched_str = str(item.get("scheduled_time") or "").strip().upper()
            try:
                sched_time = datetime.strptime(sched_str, "%I:%M %p").time()
            except ValueError:
                continue
            if (now_dt - datetime.combine(now_dt.date(), sched_time)).total_seconds() > 180:
                if nid is not None:
                    by_id[nid] = item
                ordered.append(item)
        return ordered

    def _build_missed_today_card(items_to_show: list[dict[str, Any]]) -> ft.Container:
        meds_by_id = {
            m.get("id"): m
            for m in ((extraction_state.get("data") or {}).get("medicines") or [])
            if m.get("id") is not None
        }
        rows: list[ft.Control] = [
            make_text(
                strings["missed_today_title"],
                tokens=tokens,
                size=t.label,
                weight=t.weight_bold,
                color=c.error,
            )
        ]
        for item in items_to_show:
            med = meds_by_id.get(item.get("medicine_id")) or {}
            loc_map = med.get("localized_fields") or {}
            lang_entry = loc_map.get(language) if isinstance(loc_map, dict) else None
            if not isinstance(lang_entry, dict):
                lang_entry = {}
            med_label = str(lang_entry.get("name") or item.get("medicine_name") or "—")
            if item.get("strength"):
                med_label = f"{med_label} · {item['strength']}"
            dosage_val = lang_entry.get("dosage") or item.get("dosage")
            sub_parts = [p for p in (item.get("scheduled_time"), dosage_val) if p]
            info_col = ft.Column(
                tight=True,
                spacing=s.xxs,
                controls=[
                    make_text(
                        med_label,
                        tokens=tokens,
                        size=t.label,
                        weight=t.weight_semibold,
                        color=c.text_primary,
                    ),
                    *(
                        [
                            make_text(
                                " · ".join(sub_parts),
                                tokens=tokens,
                                size=t.caption,
                                color=c.text_secondary,
                            )
                        ]
                        if sub_parts
                        else []
                    ),
                ],
            )
            taken_btn = ft.FilledButton(
                content=make_text(
                    strings["taken_btn"],
                    tokens=tokens,
                    size=t.caption,
                    weight=t.weight_medium,
                    color=c.bg,
                ),
                bgcolor=c.success,
                color=c.bg,
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=r.sm)),
                on_click=lambda _e, target=item: page.run_task(
                    _handle_mark_missed_taken, target
                ),
            )
            rows.append(
                ft.Row(
                    spacing=s.sm,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[ft.Container(expand=True, content=info_col), taken_btn],
                )
            )

        return ft.Container(
            bgcolor=c.bg,
            border=ft.Border.all(width=sz.border_width, color=c.error),
            border_radius=r.lg,
            padding=ft.Padding.all(s.md),
            content=ft.Column(
                tight=True,
                spacing=s.sm,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=rows,
            ),
        )

    def _sync_view() -> None:
        tab = current_tab["value"]
        for key, icon_default, icon_active, _lbl in nav_defs:
            is_active = key == tab
            icon_ctrl, label_ctrl = nav_widgets[key]
            icon_ctrl.icon = icon_active if is_active else icon_default
            icon_ctrl.color = c.accent_purple if is_active else c.text_secondary
            label_ctrl.color = c.accent_purple if is_active else c.text_secondary
            label_ctrl.weight = t.weight_semibold if is_active else t.weight_medium

        if tab == "home":
            effective_missed = _effective_missed_items()
            if effective_missed:
                body.alignment = ft.Alignment.CENTER
                body.padding = ft.Padding.symmetric(horizontal=s.md, vertical=s.md)
                body.content = ft.Column(
                    scroll=ft.ScrollMode.AUTO,
                    tight=True,
                    spacing=s.md,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        _build_missed_today_card(effective_missed),
                        error_text,
                        ft.Row(
                            alignment=ft.MainAxisAlignment.CENTER,
                            controls=[scan_cta],
                        ),
                    ],
                )
            else:
                body.alignment = ft.Alignment.CENTER
                body.padding = ft.Padding.symmetric(horizontal=s.md)
                body.content = scan_cta
        elif tab == "gallery":
            tiles = _build_gallery_tiles()
            photo_grid.controls = tiles
            if tiles:
                avail_w = min(page.width or sz.mobile_max_width, sz.mobile_max_width) - 2 * s.md
                tile_side = max(sz.thumb_size, int((avail_w - s.sm) // 2))
                max_two_row_height = sz.preview_image_height + sz.cta_height
                photo_grid.height = (
                    tile_side
                    if len(tiles) <= 2
                    else min(tile_side * 2 + s.sm, max_two_row_height)
                )
                body.alignment = ft.Alignment.TOP_CENTER
                body.padding = ft.Padding.symmetric(horizontal=s.md, vertical=s.md)
                body.content = ft.Column(
                    tight=True,
                    spacing=s.md,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        photo_grid,
                        error_text,
                        ft.Row(controls=[analyze_btn]),
                        ft.Row(alignment=ft.MainAxisAlignment.CENTER, controls=[scan_cta]),
                    ],
                )
            elif "gallery" in (loading_tabs or set()):
                body.alignment = ft.Alignment.CENTER
                body.padding = ft.Padding.symmetric(horizontal=s.lg)
                body.content = ft.ProgressRing(color=c.accent_purple)
            else:
                body.alignment = ft.Alignment.CENTER
                body.padding = ft.Padding.symmetric(horizontal=s.lg)
                body.content = ft.Column(
                    tight=True,
                    spacing=s.md,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        make_text(
                            strings["no_photos_hint"],
                            tokens=tokens,
                            size=t.body,
                            color=c.text_secondary,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        scan_cta,
                    ],
                )
        elif tab == "dashboard":
            body.alignment = ft.Alignment.TOP_CENTER
            body.padding = ft.Padding.symmetric(horizontal=s.md, vertical=s.md)
            if "dashboard" in (loading_tabs or set()) and not analytics_data:
                body.alignment = ft.Alignment.CENTER
                body.content = ft.ProgressRing(color=c.accent_purple)
            else:
                body.content = _build_dashboard_view()
        elif tab == "response":
            body.alignment = ft.Alignment.TOP_CENTER
            body.padding = ft.Padding.symmetric(horizontal=s.md, vertical=s.md)
            body.content = _build_response_cards()
        else:
            body.alignment = ft.Alignment.TOP_CENTER
            body.padding = 0
            body.content = ft.Column(
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    build_profile_body(
                        page,
                        user=user,
                        token=token or "",
                        tokens=tokens,
                        on_back=None,
                        on_saved=on_profile_saved,
                        on_logout=on_logout,
                    )
                ],
            )

    _sync_view()

    page.bgcolor = c.bg
    page.padding = 0
    page.vertical_alignment = ft.MainAxisAlignment.START
    page.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

    page.controls.clear()
    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Container(
                bgcolor=c.bg,
                alignment=ft.Alignment.TOP_CENTER,
                expand=True,
                content=ft.Container(
                    max_width=sz.mobile_max_width,
                    bgcolor=c.bg,
                    expand=True,
                    content=ft.Column(
                        spacing=0,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[navbar, body, bottom_nav],
                    ),
                ),
            ),
        )
    )
    page.update()
