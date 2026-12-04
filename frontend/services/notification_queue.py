"""FIFO one-by-one notification queue and 30-second device-time background checker."""

import asyncio
import json
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable, Optional

import flet as ft
import flet_notifications as fn

try:
    from services.i18n import get_strings
    from services.logger import log_debug
    from services.notification_audio import NotificationAudioController
    from services.notification_presenter import (
        _resolve_med_display,
        build_alarm_notification_options,
        show_foreground_dialog,
        show_system_notification,
    )
    from theme import THEME, ThemeTokens
except ImportError:
    from frontend.services.i18n import get_strings
    from frontend.services.logger import log_debug
    from frontend.services.notification_audio import NotificationAudioController
    from frontend.services.notification_presenter import (
        _resolve_med_display,
        build_alarm_notification_options,
        show_foreground_dialog,
        show_system_notification,
    )
    from frontend.theme import THEME, ThemeTokens


class NotificationQueueManager:
    """Checks device time every 30s and delivers pending notifications one-by-one."""

    def __init__(
        self,
        page: ft.Page,
        *,
        session_state: dict[str, Any],
        notifications_service: fn.Notifications,
        audio_controller: NotificationAudioController,
        respond_fn: Callable[[str, list[int], str], Awaitable[Any]],
        snooze_fn: Callable[[str, list[int], str], Awaitable[Any]],
        refresh_fn: Callable[[], Awaitable[None]],
        on_ui_refresh: Callable[[], None],
        tokens: ThemeTokens = THEME,
        check_interval_seconds: float = 30.0,
    ) -> None:
        self._page = page
        self._state = session_state
        self._notifications = notifications_service
        self._audio = audio_controller
        self._respond_fn = respond_fn
        self._snooze_fn = snooze_fn
        self._refresh_fn = refresh_fn
        self._on_ui_refresh = on_ui_refresh
        self._tokens = tokens
        self._interval = check_interval_seconds

        self.is_foreground: bool = True
        self.active_notif: Optional[dict[str, Any]] = None
        self.triggered_ids: set[int] = set()
        self._loop_task: Optional[asyncio.Task[Any]] = None
        self._pending_native_event: Optional[tuple[int, str]] = None

        self._notifications.on_action = self.handle_native_action
        self._notifications.on_tap = self.handle_native_tap

    def on_lifecycle_change(self, e: Any) -> None:
        raw_state = str(getattr(e, "state", "") or "").lower()
        was_bg = not self.is_foreground
        self.is_foreground = "resumed" in raw_state or raw_state == ""
        if self.is_foreground and was_bg:
            try:
                self._page.run_task(self.check_due_now)
            except Exception:
                pass

    async def check_due_now(self) -> None:
        """Immediately check for a due pending notification (e.g., right on app resume)."""
        if (
            self._state.get("token")
            and self._state.get("user")
            and self.active_notif is None
        ):
            due = self._find_next_due(datetime.now())
            if due is not None:
                await self.trigger_notification(due)

    def start(self) -> None:
        if self._loop_task and not self._loop_task.done():
            return
        if not getattr(self._page, "web", False):
            async def _safe_request_perms() -> None:
                try:
                    await self._notifications.request_permissions()
                    try:
                        if not await self._notifications.can_schedule_exact_alarms():
                            await self._notifications.request_exact_alarm_permission()
                    except Exception:
                        pass
                    try:
                        await self._notifications.request_full_screen_intent_permission()
                    except Exception:
                        pass
                except Exception as exc:
                    log_debug("QUEUE", f"Notification permission request skipped: {exc!r}")

            self._page.run_task(_safe_request_perms)
        self._loop_task = asyncio.create_task(self._checker_loop())

    async def sync_os_schedules(self) -> None:
        """Sync today's pending notifications with Android/OS AlarmManager without duplicates."""
        if getattr(self._page, "web", False):
            return
        now_dt = datetime.now()
        today_iso = now_dt.date().isoformat()
        language = self._state.get("language") or "en"
        strings = get_strings(language)
        medicines = (self._state.get("extraction_result") or {}).get("medicines") or []
        photos = self._state.get("uploaded_photos") or []

        try:
            pending_os = await self._notifications.get_pending()
        except Exception as exc:
            log_debug("QUEUE", f"OS get_pending skipped: {exc!r}")
            return

        os_payload_by_id: dict[int, dict[str, Any]] = {}
        for p in pending_os:
            try:
                os_payload_by_id[int(p.id)] = json.loads(p.payload or "{}")
            except Exception:
                os_payload_by_id[int(p.id)] = {}

        schedule_mode = fn.AndroidScheduleMode.INEXACT_ALLOW_WHILE_IDLE
        try:
            if await self._notifications.can_schedule_exact_alarms():
                schedule_mode = fn.AndroidScheduleMode.EXACT_ALLOW_WHILE_IDLE
        except Exception:
            pass

        wanted_ids: set[int] = set()
        for item in self._state.get("today_notifications") or []:
            nid = item.get("id")
            if nid is None:
                continue
            notif_id = int(nid)
            if item.get("status") != "pending":
                continue
            sched_str = str(item.get("scheduled_time") or "").strip().upper()
            try:
                sched_time = datetime.strptime(sched_str, "%I:%M %p").time()
            except ValueError:
                continue
            when_dt = datetime.combine(now_dt.date(), sched_time)
            if when_dt <= now_dt:
                continue

            wanted_ids.add(notif_id)
            existing = os_payload_by_id.get(notif_id)
            if (
                existing is not None
                and existing.get("scheduled_time") == sched_str
                and existing.get("date") == today_iso
            ):
                continue

            med_label, _ = _resolve_med_display(item, medicines, photos)
            food = item.get("food_instruction")
            body = f"{med_label} — {food}" if food else med_label
            payload_str = json.dumps(
                {
                    "notification_id": notif_id,
                    "scheduled_time": sched_str,
                    "date": today_iso,
                }
            )
            try:
                await self._notifications.schedule(
                    notif_id,
                    when=when_dt,
                    title=strings["reminder_title"],
                    body=body,
                    payload=payload_str,
                    actions=[
                        fn.NotificationAction(id="taken", title=strings["taken_btn"]),
                        fn.NotificationAction(id="not_taken", title=strings["not_taken_btn"]),
                        fn.NotificationAction(id="snooze", title=strings["snooze_btn"]),
                    ],
                    options=build_alarm_notification_options(),
                    schedule_mode=schedule_mode,
                )
            except Exception as exc:
                log_debug("QUEUE", f"OS schedule failed for id={notif_id}: {exc!r}")

        for stale_id in set(os_payload_by_id) - wanted_ids:
            try:
                await self._notifications.cancel(stale_id)
            except Exception:
                pass

    async def stop(self) -> None:
        if self._loop_task and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except (asyncio.CancelledError, Exception):
                pass
        self._loop_task = None
        self.active_notif = None
        self.triggered_ids.clear()
        await self._audio.stop()

    def _find_next_due(self, now_dt: datetime) -> Optional[dict[str, Any]]:
        due_candidates: list[tuple[datetime, int, dict[str, Any]]] = []
        for item in self._state.get("today_notifications") or []:
            if item.get("status") != "pending":
                continue
            nid = item.get("id")
            if nid is None or int(nid) in self.triggered_ids:
                continue
            sched_str = str(item.get("scheduled_time") or "").strip().upper()
            try:
                sched_time = datetime.strptime(sched_str, "%I:%M %p").time()
            except ValueError:
                continue
            sched_dt = datetime.combine(now_dt.date(), sched_time)
            delta = (now_dt - sched_dt).total_seconds()
            if 0 <= delta <= 180:
                due_candidates.append((sched_dt, int(nid), item))
        if not due_candidates:
            return None
        due_candidates.sort(key=lambda entry: (entry[0], entry[1]))
        return due_candidates[0][2]

    async def _checker_loop(self) -> None:
        while True:
            try:
                await self.check_due_now()
            except Exception as exc:
                log_debug("QUEUE", f"Checker loop error: {exc}")
            await asyncio.sleep(self._interval)

    async def trigger_notification(
        self,
        notif: dict[str, Any],
        *,
        open_snooze: bool = False,
        force_foreground: bool = False,
    ) -> None:
        token = self._state.get("token") or ""
        user = self._state.get("user") or {}
        phone = user.get("phone_number") or ""
        language = self._state.get("language") or "en"
        notif_id = int(notif["id"])
        med_id = int(notif["medicine_id"])

        self.active_notif = notif
        self.triggered_ids.add(notif_id)

        medicines = (self._state.get("extraction_result") or {}).get("medicines") or []
        photos = self._state.get("uploaded_photos") or []

        if force_foreground or self.is_foreground or getattr(self._page, "web", False) or open_snooze:
            show_foreground_dialog(
                self._page,
                notif=notif,
                medicines=medicines,
                uploaded_photos=photos,
                language=language,
                on_respond=self.handle_respond,
                on_snooze=self.handle_snooze,
                on_dismiss=self.handle_dismiss,
                open_snooze=open_snooze,
                tokens=self._tokens,
            )
        else:
            try:
                await show_system_notification(
                    self._notifications,
                    notif=notif,
                    medicines=medicines,
                    uploaded_photos=photos,
                    language=language,
                )
            except Exception as exc:
                log_debug("QUEUE", f"System notification failed, showing dialog: {exc}")
                show_foreground_dialog(
                    self._page,
                    notif=notif,
                    medicines=medicines,
                    uploaded_photos=photos,
                    language=language,
                    on_respond=self.handle_respond,
                    on_snooze=self.handle_snooze,
                    on_dismiss=self.handle_dismiss,
                    open_snooze=open_snooze,
                    tokens=self._tokens,
                )

        if not open_snooze:
            await self._audio.start_reminder(
                token=token,
                phone=phone,
                medicine_id=med_id,
                language=language,
            )

    async def handle_respond(self, notif_id: int, choice: str) -> None:
        await self._audio.stop()
        if not getattr(self._page, "web", False):
            try:
                await self._notifications.cancel(int(notif_id))
            except Exception:
                pass
        token = self._state.get("token")
        if token and int(notif_id) > 0:
            try:
                await self._respond_fn(token, [int(notif_id)], choice)
                await self._refresh_fn()
                self._on_ui_refresh()
            except Exception as exc:
                log_debug("QUEUE", f"Respond failed: {exc}")
        self.active_notif = None

    async def handle_snooze(self, notif_id: int, minutes: int) -> None:
        await self._audio.stop()
        token = self._state.get("token")
        new_time_str = (datetime.now() + timedelta(minutes=minutes)).strftime("%I:%M %p")
        if token and int(notif_id) > 0:
            try:
                await self._snooze_fn(token, [int(notif_id)], new_time_str)
                await self._refresh_fn()
                self._on_ui_refresh()
                asyncio.create_task(self.sync_os_schedules())
            except Exception as exc:
                log_debug("QUEUE", f"Snooze failed: {exc}")
        self.triggered_ids.discard(int(notif_id))
        self.active_notif = None

    async def handle_dismiss(self) -> None:
        await self._audio.stop()
        self.active_notif = None

    async def _execute_native_event(self, notif_id: int, action_id: str) -> None:
        if action_id in {"taken", "not_taken"}:
            await self.handle_respond(notif_id, action_id)
            return

        # Tap on body ("open") or "snooze" button: ensure data is loaded, bring up dialog
        await self._audio.stop()
        if not (self._state.get("today_notifications") or []):
            await self._refresh_fn()
        target = next(
            (
                item
                for item in (self._state.get("today_notifications") or [])
                if item.get("id") == notif_id
            ),
            self.active_notif,
        )
        if target is not None:
            try:
                await self._page.window.to_front()
            except Exception:
                pass
            await self.trigger_notification(
                target,
                open_snooze=(action_id == "snooze"),
                force_foreground=True,
            )

    async def process_pending_native_action(self) -> None:
        """Execute any notification tap/action that arrived during cold app startup."""
        pending = self._pending_native_event
        if pending is None or not self._state.get("token"):
            return
        self._pending_native_event = None
        notif_id, action_id = pending
        await self._execute_native_event(notif_id, action_id)

    async def handle_native_tap(self, e: Any) -> None:
        raw_payload = getattr(e, "payload", None)
        if not raw_payload:
            return
        try:
            data = json.loads(raw_payload)
            notif_id = int(data["notification_id"])
        except Exception:
            return
        if not self._state.get("token"):
            self._pending_native_event = (notif_id, "open")
            return
        await self._execute_native_event(notif_id, "open")

    async def handle_native_action(self, e: Any) -> None:
        action_id = getattr(e, "action_id", None)
        raw_payload = getattr(e, "payload", None)
        if action_id not in {"taken", "not_taken", "snooze"} or not raw_payload:
            return
        try:
            data = json.loads(raw_payload)
            notif_id = int(data["notification_id"])
        except Exception:
            return
        if not self._state.get("token"):
            self._pending_native_event = (notif_id, action_id)
            return
        await self._execute_native_event(notif_id, action_id)
