"""MediDrishti AI mobile-first Flet application entrypoint."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    import winsound
except ImportError:  # Non-Windows platforms (e.g. Android)
    winsound = None  # type: ignore[assignment]

import flet as ft
import flet_audio as fa
import flet_notifications as fn

try:
    from components.layout import make_text
    from components.loader import hide_loader, show_loader
    from screens.home import show_home
    from screens.language import show_language
    from screens.launcher import show_launcher
    from screens.login import show_login
    from screens.medicine_finder import open_scan_source_sheet
    from screens.profile import show_profile
    from services.api import (
        ApiError,
        complete_registration,
        delete_saved_medicine,
        delete_uploaded_image,
        download_image_content,
        extract_local_medicine_information,
        fetch_auth_status,
        fetch_extraction_status,
        fetch_monthly_analytics,
        fetch_notification_voice_audio,
        fetch_registered_image_records,
        fetch_saved_medicines,
        fetch_today_notifications,
        issue_auth_token,
        register_local_images,
        respond_to_notifications,
        snooze_notifications,
        upload_image_content,
    )
    from services.i18n import DEFAULT_LANGUAGE, get_strings
    from services.local_images import delete_local_image, load_local_image, save_local_image
    from services.local_voice import (
        delete_local_voices_for_medicine,
        load_local_voice_by_key,
        save_local_voice,
    )
    from services.logger import log_debug
    from services.notification_audio import NotificationAudioController
    from services.notification_queue import NotificationQueueManager
    from theme import THEME, ThemeTokens, apply_app_theme, get_theme, sync_web_assets
except ImportError:
    from frontend.components.layout import make_text
    from frontend.components.loader import hide_loader, show_loader
    from frontend.screens.home import show_home
    from frontend.screens.language import show_language
    from frontend.screens.launcher import show_launcher
    from frontend.screens.login import show_login
    from frontend.screens.medicine_finder import open_scan_source_sheet
    from frontend.screens.profile import show_profile
    from frontend.services.api import (
        ApiError,
        complete_registration,
        delete_saved_medicine,
        delete_uploaded_image,
        download_image_content,
        extract_local_medicine_information,
        fetch_auth_status,
        fetch_extraction_status,
        fetch_monthly_analytics,
        fetch_notification_voice_audio,
        fetch_registered_image_records,
        fetch_saved_medicines,
        fetch_today_notifications,
        issue_auth_token,
        register_local_images,
        respond_to_notifications,
        snooze_notifications,
        upload_image_content,
    )
    from frontend.services.i18n import DEFAULT_LANGUAGE, get_strings
    from frontend.services.local_images import delete_local_image, load_local_image, save_local_image
    from frontend.services.local_voice import (
        delete_local_voices_for_medicine,
        load_local_voice_by_key,
        save_local_voice,
    )
    from frontend.services.logger import log_debug
    from frontend.services.notification_audio import NotificationAudioController
    from frontend.services.notification_queue import NotificationQueueManager
    from frontend.theme import THEME, ThemeTokens, apply_app_theme, get_theme, sync_web_assets

JWT_STORAGE_KEY = "medidrishti_jwt"
USER_STORAGE_KEY = "medidrishti_user"
THEME_STORAGE_KEY = "medidrishti_theme_mode"


def main(page: ft.Page) -> None:
    """Initialize theme, restore 24h JWT session if valid, or run onboarding."""
    page.title = "MediDrishti AI"
    apply_app_theme(page, THEME)

    storage = ft.SharedPreferences()
    file_picker = ft.FilePicker()
    notifications_service = fn.Notifications()
    audio_player = fa.Audio()

    session_state: dict[str, Any] = {
        "language": DEFAULT_LANGUAGE,
        "theme_mode": "light",
        "current_screen": "launcher",
        "profile_allow_back": False,
        "token": None,
        "user": None,
        "active_tab": "home",
        "medicine_photos": [],
        "uploaded_photos": [],
        "extraction_result": None,
        "today_notifications": [],
        "missed_today": [],
        "analytics_data": None,
        "home_loaded": False,
        "gallery_loaded": False,
        "dashboard_loaded": False,
        "response_loaded": False,
        "profile_loaded": False,
        "loading_tabs": set(),
        "voice_sync_in_progress": False,
        "voice_sync_done": 0,
        "voice_sync_total": 0,
        "voice_sync_task": None,
        "storage": storage,
        "file_picker": file_picker,
        "audio_player": audio_player,
        "active_wav_bytes": None,
    }
    page.data = session_state

    def _active_tokens() -> ThemeTokens:
        return get_theme(session_state["theme_mode"])

    audio_controller = NotificationAudioController(
        page,
        audio_player,
        fetch_voice_fn=fetch_notification_voice_audio,
    )

    async def _get_saved_session() -> tuple[str | None, dict[str, Any] | None]:
        try:
            saved_tok, saved_user_raw = await asyncio.gather(
                asyncio.wait_for(storage.get(JWT_STORAGE_KEY), timeout=1.5),
                asyncio.wait_for(storage.get(USER_STORAGE_KEY), timeout=1.5),
            )
            tok = saved_tok if isinstance(saved_tok, str) and saved_tok else None
            user_obj = (
                json.loads(saved_user_raw)
                if isinstance(saved_user_raw, str) and saved_user_raw
                else None
            )
            return tok, user_obj if isinstance(user_obj, dict) else None
        except Exception:
            return None, None

    async def _save_session(token: str, user: dict[str, Any] | None = None) -> None:
        session_state["token"] = token
        try:
            await asyncio.wait_for(storage.set(JWT_STORAGE_KEY, token), timeout=3.0)
            if user is not None:
                await asyncio.wait_for(
                    storage.set(USER_STORAGE_KEY, json.dumps(user)), timeout=3.0
                )
            log_debug("AUTH", "Saved JWT session to storage")
        except Exception as exc:
            log_debug("AUTH", f"Failed to save JWT session: {exc}")

    async def _save_user_cache(user: dict[str, Any]) -> None:
        try:
            await asyncio.wait_for(
                storage.set(USER_STORAGE_KEY, json.dumps(user)), timeout=3.0
            )
            log_debug("AUTH", "Updated cached user profile in storage")
        except Exception as exc:
            log_debug("AUTH", f"Failed to update cached user profile: {exc}")

    async def _clear_token() -> None:
        await notification_queue.stop()
        sync_task = session_state.get("voice_sync_task")
        if sync_task and not sync_task.done():
            sync_task.cancel()
        session_state["voice_sync_task"] = None
        session_state["voice_sync_in_progress"] = False
        session_state["voice_sync_done"] = 0
        session_state["voice_sync_total"] = 0
        try:
            page.window.prevent_close = False
        except Exception:
            pass
        session_state["token"] = None
        session_state["user"] = None
        session_state["active_tab"] = "home"
        session_state["home_loaded"] = False
        session_state["gallery_loaded"] = False
        session_state["dashboard_loaded"] = False
        session_state["response_loaded"] = False
        session_state["profile_loaded"] = False
        session_state["loading_tabs"].clear()
        session_state["extraction_result"] = None
        session_state["analytics_data"] = None
        session_state["today_notifications"].clear()
        session_state["missed_today"].clear()
        session_state["medicine_photos"].clear()
        session_state["uploaded_photos"].clear()
        try:
            await asyncio.wait_for(storage.remove(JWT_STORAGE_KEY), timeout=2.0)
            await asyncio.wait_for(storage.remove(USER_STORAGE_KEY), timeout=2.0)
            log_debug("AUTH", "Removed JWT session from storage")
        except Exception as exc:
            log_debug("AUTH", f"Failed to remove JWT session: {exc}")

    async def _stop_tts_audio() -> None:
        await audio_controller.stop()
        session_state["active_wav_bytes"] = None

    async def _logout() -> None:
        log_debug("AUTH", "Logging out user")
        await _stop_tts_audio()
        hide_loader(page)
        try:
            page.pop_dialog()
        except Exception:
            pass
        await _clear_token()
        _open_language()

    async def _load_uploaded_images() -> None:
        token = session_state["token"]
        phone = (session_state["user"] or {}).get("phone_number")
        if not token or not phone:
            return
        try:
            records = await fetch_registered_image_records(token)
            hydrated: list[dict[str, Any]] = []
            for rec in records:
                image_id = int(rec["id"])
                img_bytes = load_local_image(phone, image_id)
                if not img_bytes:
                    img_bytes = await download_image_content(token, image_id)
                    if img_bytes:
                        save_local_image(phone, image_id, img_bytes)
                if img_bytes:
                    hydrated.append({**rec, "bytes": img_bytes, "preview_bytes": img_bytes})
            session_state["uploaded_photos"] = hydrated
            session_state["gallery_loaded"] = True
        except ApiError:
            pass

    async def _load_saved_medicines_and_notifications() -> None:
        token = session_state["token"]
        if not token:
            return
        try:
            saved_meds, today_data = await asyncio.gather(
                fetch_saved_medicines(token),
                fetch_today_notifications(token),
            )
            session_state["extraction_result"] = {"medicines": saved_meds} if saved_meds else None
            session_state["today_notifications"] = today_data.get("notifications") or []
            session_state["missed_today"] = today_data.get("not_taken_today") or []
            session_state["response_loaded"] = True
            session_state["home_loaded"] = True
            session_state["dashboard_loaded"] = False
            _start_voice_sync_if_needed()
            asyncio.create_task(notification_queue.sync_os_schedules())
            asyncio.create_task(notification_queue.process_pending_native_action())
        except ApiError:
            pass

    notification_queue = NotificationQueueManager(
        page,
        session_state=session_state,
        notifications_service=notifications_service,
        audio_controller=audio_controller,
        respond_fn=respond_to_notifications,
        snooze_fn=snooze_notifications,
        refresh_fn=_load_saved_medicines_and_notifications,
        on_ui_refresh=lambda: (
            _open_home(session_state["user"]) if session_state.get("user") else None
        ),
        tokens=_active_tokens(),
        check_interval_seconds=30.0,
    )
    page.on_app_lifecycle_state_change = notification_queue.on_lifecycle_change

    def _rerender_current_screen() -> None:
        scr = session_state.get("current_screen")
        if scr == "home" and session_state.get("user"):
            _open_home(session_state["user"])
        elif scr == "profile":
            _open_profile(allow_back=bool(session_state.get("profile_allow_back")))
        elif scr == "login":
            _open_login(session_state["language"])
        elif scr == "language":
            _open_language()

    async def _toggle_theme_mode() -> None:
        new_mode = "dark" if session_state["theme_mode"] != "dark" else "light"
        session_state["theme_mode"] = new_mode
        toks = _active_tokens()
        apply_app_theme(page, toks, mode=new_mode)
        notification_queue._tokens = toks
        _rerender_current_screen()
        try:
            await asyncio.wait_for(storage.set(THEME_STORAGE_KEY, new_mode), timeout=2.0)
        except Exception:
            pass

    session_state["on_toggle_theme"] = lambda: page.run_task(_toggle_theme_mode)

    def _collect_missing_voice_tasks(
        phone: str, meds: list[dict[str, Any]]
    ) -> list[tuple[int, str]]:
        tasks: list[tuple[int, str]] = []
        seen_med_ids: set[int] = set()
        for med in meds:
            med_id = med.get("id")
            if med_id is None:
                continue
            mid = int(med_id)
            if mid in seen_med_ids:
                continue
            seen_med_ids.add(mid)
            for lang in ("en", "hi", "te"):
                lookup_key = f"med:{mid}:{lang}"
                if load_local_voice_by_key(phone, lookup_key) is None:
                    tasks.append((mid, lang))
        return tasks

    async def _sync_all_medicine_voices(
        tasks: list[tuple[int, str]],
    ) -> None:
        token = session_state["token"]
        phone = (session_state.get("user") or {}).get("phone_number") or ""
        if not token or not phone or not tasks:
            return
        session_state["voice_sync_in_progress"] = True
        session_state["voice_sync_done"] = 0
        session_state["voice_sync_total"] = len(tasks)
        try:
            page.window.prevent_close = True
        except Exception:
            pass
        if session_state["user"] and session_state["active_tab"] == "response":
            _open_home(session_state["user"])
        try:
            sem = asyncio.Semaphore(4)

            async def _fetch_one(med_id: int, lang: str) -> None:
                if session_state["token"] != token:
                    return
                lookup_key = f"med:{med_id}:{lang}"
                if load_local_voice_by_key(phone, lookup_key) is not None:
                    return
                async with sem:
                    if session_state["token"] != token:
                        return
                    try:
                        wav_bytes, voice_id = await fetch_notification_voice_audio(
                            token,
                            medicine_id=med_id,
                            language=lang,
                        )
                        if wav_bytes:
                            save_local_voice(
                                phone,
                                voice_id,
                                wav_bytes,
                                lookup_key=lookup_key,
                                medicine_id=med_id,
                            )
                    except (ApiError, Exception) as exc:
                        log_debug("TTS", f"Background voice sync failed ({lookup_key}): {exc}")

            coros = [_fetch_one(med_id, lang) for med_id, lang in tasks]
            for fut in asyncio.as_completed(coros):
                await fut
                session_state["voice_sync_done"] += 1
                if session_state["user"] and session_state["active_tab"] == "response":
                    _open_home(session_state["user"])
        finally:
            session_state["voice_sync_in_progress"] = False
            session_state["voice_sync_task"] = None
            try:
                page.window.prevent_close = False
            except Exception:
                pass
            if session_state["user"] and session_state["active_tab"] == "response":
                _open_home(session_state["user"])

    def _start_voice_sync_if_needed() -> None:
        phone = (session_state.get("user") or {}).get("phone_number") or ""
        meds = (session_state.get("extraction_result") or {}).get("medicines") or []
        if not phone or not meds or session_state["voice_sync_in_progress"]:
            return
        tasks = _collect_missing_voice_tasks(phone, meds)
        if not tasks:
            return
        session_state["voice_sync_task"] = asyncio.create_task(
            _sync_all_medicine_voices(tasks)
        )

    async def _hydrate_home_data() -> None:
        await asyncio.gather(
            _load_uploaded_images(),
            _load_saved_medicines_and_notifications(),
        )
        if session_state["user"] and session_state["token"]:
            _open_home(session_state["user"])

    async def _upload_scanned_images(photos: list[dict[str, Any]]) -> None:
        token = session_state["token"]
        phone = (session_state["user"] or {}).get("phone_number")
        if not token or not phone or not photos:
            return
        show_loader(page, tokens=_active_tokens())
        try:
            reg = await register_local_images(token, photos)
            records = reg.get("images") or []
            upload_tasks = []
            for photo, rec in zip(photos, records):
                raw = photo.get("bytes")
                if not raw and photo.get("path"):
                    raw = Path(photo["path"]).read_bytes()
                if raw:
                    image_id = int(rec["id"])
                    save_local_image(phone, image_id, raw)
                    mime = str(rec.get("mime_type") or photo.get("mime_type") or "image/jpeg")
                    upload_tasks.append(upload_image_content(token, image_id, raw, mime_type=mime))
            if upload_tasks:
                await asyncio.gather(*upload_tasks, return_exceptions=True)
            photos.clear()
            await _load_uploaded_images()
        finally:
            hide_loader(page)

    async def _delete_uploaded_image(item: dict[str, Any]) -> None:
        token = session_state["token"]
        phone = (session_state["user"] or {}).get("phone_number")
        image_id = item.get("id")
        if not token or not phone or image_id is None:
            return
        show_loader(page, tokens=_active_tokens())
        try:
            await delete_uploaded_image(token, int(image_id))
            delete_local_image(phone, int(image_id))
            await _load_uploaded_images()
            if session_state["user"]:
                _open_home(session_state["user"])
        finally:
            hide_loader(page)

    async def _analyze_gallery_images() -> dict[str, Any]:
        token = session_state["token"]
        if not token or not session_state["uploaded_photos"]:
            return {"medicines": []}
        session_state["today_notifications"].clear()
        session_state["missed_today"].clear()
        show_loader(page, tokens=_active_tokens())
        try:
            result = await extract_local_medicine_information(
                token,
                session_state["uploaded_photos"],
                language=session_state["language"],
            )
            if result.get("status") == "processing":
                for _ in range(60):
                    await asyncio.sleep(1.0)
                    st = await fetch_extraction_status(token)
                    if st.get("status") != "processing":
                        if st.get("status") == "error" and st.get("error"):
                            raise ApiError(str(st["error"]))
                        break
            session_state["extraction_result"] = result
            session_state["active_tab"] = "response"
            await _load_saved_medicines_and_notifications()
            strings = get_strings(session_state["language"])
            page.show_dialog(
                ft.SnackBar(
                    content=make_text(
                        strings["reminder_set_msg"],
                        tokens=THEME,
                        size=THEME.typography.label,
                        color=THEME.colors.bg,
                    ),
                    bgcolor=THEME.colors.accent_purple,
                    duration=2500,
                )
            )
            return session_state["extraction_result"] or result
        finally:
            hide_loader(page)

    async def _play_tts_audio(**fetch_kwargs: Any) -> None:
        token = session_state["token"]
        phone = (session_state.get("user") or {}).get("phone_number") or ""
        if not token:
            return
        lang = str(fetch_kwargs.get("language") or session_state.get("language") or "en")
        med_id_arg = fetch_kwargs.get("medicine_id")
        if med_id_arg is not None:
            lookup_key = f"med:{int(med_id_arg)}:{lang}"
        else:
            n_ids = sorted(int(i) for i in (fetch_kwargs.get("notification_ids") or []))
            lookup_key = f"notif:{','.join(str(i) for i in n_ids)}:{lang}"

        wav_bytes = load_local_voice_by_key(phone, lookup_key) if phone else None
        if wav_bytes:
            log_debug("TTS", f"Loaded voice audio from local storage key={lookup_key}")
        else:
            log_debug("TTS", f"Fetching voice audio args={fetch_kwargs}")
            show_loader(page, tokens=_active_tokens())
            try:
                wav_bytes, voice_id = await fetch_notification_voice_audio(token, **fetch_kwargs)
                if phone and wav_bytes:
                    save_local_voice(
                        phone,
                        voice_id,
                        wav_bytes,
                        lookup_key=lookup_key,
                        medicine_id=int(med_id_arg) if med_id_arg is not None else None,
                    )
            except (ApiError, Exception) as exc:
                hide_loader(page)
                log_debug("TTS", f"Fetch error: {exc}")
                return
            hide_loader(page)
        log_debug("TTS", f"Playing {len(wav_bytes)} WAV bytes via NotificationAudioController")
        session_state["active_wav_bytes"] = wav_bytes
        await audio_controller.stop()
        await audio_controller.play_bytes(wav_bytes)

    async def _delete_medicine(med: dict[str, Any]) -> None:
        token = session_state["token"]
        med_id = med.get("id")
        if not token or med_id is None:
            return
        await _stop_tts_audio()
        show_loader(page, tokens=_active_tokens())
        try:
            log_debug("MED", f"Deleting medicine_id={med_id}")
            deleted_voice_ids = await delete_saved_medicine(token, int(med_id))
            phone = (session_state.get("user") or {}).get("phone_number") or ""
            if phone:
                delete_local_voices_for_medicine(phone, int(med_id), voice_ids=deleted_voice_ids)
            session_state["extraction_result"] = None
            await _load_saved_medicines_and_notifications()
            if session_state["user"]:
                _open_home(session_state["user"])
        finally:
            hide_loader(page)

    async def _play_voice_for_notifications(notification_ids: list[int]) -> None:
        if notification_ids:
            await _play_tts_audio(notification_ids=notification_ids)

    async def _play_voice_for_medicine(
        med: dict[str, Any],
        time_slot: str | None = None,
    ) -> None:
        med_id = med.get("id")
        if med_id is None:
            return
        await _play_tts_audio(
            medicine_id=int(med_id),
            language=session_state["language"],
        )

    def _open_scan_medicine() -> None:
        if not session_state["user"]:
            return
        open_scan_source_sheet(
            page,
            photos=session_state["medicine_photos"],
            file_picker=file_picker,
            language=session_state["language"],
            tokens=_active_tokens(),
            on_submit=_upload_scanned_images,
            on_done=_on_scan_done,
        )

    def _on_scan_done() -> None:
        session_state["active_tab"] = "gallery"
        if session_state["user"]:
            _open_home(session_state["user"])

    async def _on_profile_saved(updated_user: dict[str, Any]) -> None:
        session_state["user"] = updated_user
        session_state["language"] = (
            updated_user.get("language_preference") or session_state["language"]
        )
        if session_state["token"]:
            asyncio.create_task(_save_user_cache(updated_user))
        await _load_saved_medicines_and_notifications()
        _open_home(updated_user)

    def _open_profile(*, allow_back: bool) -> None:
        user = session_state["user"]
        token = session_state["token"]
        if not user or not token:
            _open_language()
            return
        session_state["current_screen"] = "profile"
        session_state["profile_allow_back"] = allow_back
        show_profile(
            page,
            user=user,
            token=token,
            tokens=_active_tokens(),
            on_back=(lambda: _open_home(session_state["user"] or user)) if allow_back else None,
            on_saved=_on_profile_saved,
            on_logout=_logout,
        )

    async def _lazy_load_gallery() -> None:
        try:
            await _load_uploaded_images()
            session_state["gallery_loaded"] = True
        finally:
            session_state["loading_tabs"].discard("gallery")
            if session_state["user"] and session_state["active_tab"] == "gallery":
                _open_home(session_state["user"])

    async def _lazy_refresh_profile() -> None:
        token = session_state["token"]
        if not token:
            session_state["loading_tabs"].discard("profile")
            return
        try:
            status = await fetch_auth_status(token)
            session_state["profile_loaded"] = True
            fresh_user = status.get("user")
            if fresh_user is not None and fresh_user != session_state.get("user"):
                session_state["user"] = fresh_user
                asyncio.create_task(_save_user_cache(fresh_user))
                if session_state["active_tab"] == "profile":
                    _open_home(fresh_user)
        except ApiError as exc:
            if exc.status_code == 401:
                await _logout()
        finally:
            session_state["loading_tabs"].discard("profile")

    async def _lazy_load_home_notifications() -> None:
        token = session_state["token"]
        if not token:
            session_state["loading_tabs"].discard("home")
            return
        try:
            today_data = await fetch_today_notifications(token)
            session_state["today_notifications"] = today_data.get("notifications") or []
            session_state["missed_today"] = today_data.get("not_taken_today") or []
            session_state["home_loaded"] = True
            asyncio.create_task(notification_queue.sync_os_schedules())
            asyncio.create_task(notification_queue.process_pending_native_action())
        except ApiError:
            pass
        finally:
            session_state["loading_tabs"].discard("home")
            if session_state["user"] and session_state["active_tab"] == "home":
                _open_home(session_state["user"])

    async def _lazy_load_medicines() -> None:
        try:
            await _load_saved_medicines_and_notifications()
            session_state["response_loaded"] = True
        finally:
            session_state["loading_tabs"].discard("response")
            if session_state["user"] and session_state["active_tab"] == "response":
                _open_home(session_state["user"])

    async def _lazy_load_dashboard() -> None:
        token = session_state["token"]
        if not token:
            session_state["loading_tabs"].discard("dashboard")
            return
        try:
            session_state["analytics_data"] = await fetch_monthly_analytics(token)
            session_state["dashboard_loaded"] = True
        except ApiError:
            pass
        finally:
            session_state["loading_tabs"].discard("dashboard")
            if session_state["user"] and session_state["active_tab"] == "dashboard":
                _open_home(session_state["user"])

    def _on_select_tab(tab_key: str) -> None:
        session_state["active_tab"] = tab_key
        loaded_key = f"{tab_key}_loaded"
        if session_state.get(loaded_key) or tab_key in session_state["loading_tabs"]:
            return
        session_state["loading_tabs"].add(tab_key)
        if session_state["user"]:
            _open_home(session_state["user"])
        if tab_key == "gallery":
            asyncio.create_task(_lazy_load_gallery())
        elif tab_key == "dashboard":
            asyncio.create_task(_lazy_load_dashboard())
        elif tab_key == "response":
            asyncio.create_task(_lazy_load_medicines())
        elif tab_key == "profile":
            asyncio.create_task(_lazy_refresh_profile())
        elif tab_key == "home":
            asyncio.create_task(_lazy_load_home_notifications())

    async def _test_slot_reminder(slot_key: str) -> None:
        if not session_state["today_notifications"]:
            await _load_saved_medicines_and_notifications()
        match = next(
            (
                item
                for item in session_state["today_notifications"]
                if item.get("time_slot") == slot_key
            ),
            None,
        )
        if match is None:
            meds = (session_state.get("extraction_result") or {}).get("medicines") or []
            med_match = next(
                (
                    m
                    for m in meds
                    if slot_key in (m.get("time_slots") or [])
                    or (slot_key == "unscheduled" and not m.get("time_slots"))
                ),
                meds[0] if meds else None,
            )
            if med_match is not None and med_match.get("id") is not None:
                match = {
                    "id": -1,
                    "medicine_id": int(med_match["id"]),
                    "medicine_name": med_match.get("name"),
                    "strength": med_match.get("strength"),
                    "food_instruction": med_match.get("food_instruction"),
                    "time_slot": slot_key,
                }
        if match is not None:
            await notification_queue.trigger_notification(match, force_foreground=True)

    async def _change_today_notification_time(notif_id: int, new_time_str: str) -> None:
        token = session_state["token"]
        if not token:
            return
        show_loader(page, tokens=_active_tokens())
        try:
            await snooze_notifications(token, [int(notif_id)], new_time_str)
            notification_queue.triggered_ids.discard(int(notif_id))
            await _load_saved_medicines_and_notifications()
            await notification_queue.sync_os_schedules()
            if session_state["user"]:
                _open_home(session_state["user"])
        finally:
            hide_loader(page)

    async def _mark_missed_taken(notification_ids: list[int]) -> None:
        token = session_state["token"]
        if not token or not notification_ids:
            return
        await respond_to_notifications(token, notification_ids, "taken")
        await _load_saved_medicines_and_notifications()
        if session_state["user"]:
            _open_home(session_state["user"])

    def _open_home(user: dict[str, Any]) -> None:
        session_state["current_screen"] = "home"
        session_state["user"] = user
        session_state["language"] = user.get("language_preference") or session_state["language"]
        notification_queue.start()
        show_home(
            page,
            user=user,
            uploaded_photos=session_state["uploaded_photos"],
            extraction_result=session_state["extraction_result"],
            today_notifications=session_state["today_notifications"],
            missed_today=session_state["missed_today"],
            analytics_data=session_state["analytics_data"],
            active_tab=session_state["active_tab"],
            loading_tabs=set(session_state["loading_tabs"]),
            voice_sync_progress=(
                (session_state["voice_sync_done"], session_state["voice_sync_total"])
                if session_state["voice_sync_in_progress"]
                else None
            ),
            token=session_state["token"],
            tokens=_active_tokens(),
            on_open_profile=lambda: _open_profile(allow_back=True),
            on_scan_medicine=_open_scan_medicine,
            on_delete_image=_delete_uploaded_image,
            on_analyze_images=_analyze_gallery_images,
            on_mark_missed_taken=_mark_missed_taken,
            on_test_slot_reminder=None,
            on_change_today_time=_change_today_notification_time,
            on_listen_medicine=_play_voice_for_medicine,
            on_delete_medicine=_delete_medicine,
            on_select_tab=_on_select_tab,
            on_profile_saved=_on_profile_saved,
            on_logout=_logout,
        )

    def _open_language() -> None:
        session_state["current_screen"] = "language"
        show_language(
            page,
            on_continue=_open_login,
            tokens=_active_tokens(),
            initial_language=session_state["language"],
        )

    async def _on_otp_verified(phone_number: str) -> None:
        log_debug("AUTH", f"Issuing JWT token for phone={phone_number}")
        selected_lang = session_state["language"]
        auth = await issue_auth_token(phone_number)
        token = auth["access_token"]
        session_state["token"] = token

        if auth["is_registered"] and auth["user"] is not None:
            user_data = dict(auth["user"])
            if user_data.get("language_preference") != selected_lang:
                user_data["language_preference"] = selected_lang
                if user_data.get("full_name") and user_data.get("age") is not None and user_data.get("gender"):
                    asyncio.create_task(
                        complete_registration(
                            token,
                            phone_number=user_data["phone_number"],
                            language_preference=selected_lang,
                            full_name=user_data["full_name"],
                            age=int(user_data["age"]),
                            gender=user_data["gender"],
                            breakfast_time=user_data.get("breakfast_time"),
                            lunch_time=user_data.get("lunch_time"),
                            dinner_time=user_data.get("dinner_time"),
                        )
                    )
            session_state["user"] = user_data
            asyncio.create_task(_save_session(token, user_data))
            _open_home(user_data)
            asyncio.create_task(_lazy_load_home_notifications())
            return

        user_stub = {
            **(auth["user"] or {"phone_number": auth["phone_number"]}),
            "language_preference": selected_lang,
        }
        session_state["user"] = user_stub
        asyncio.create_task(_save_session(token, user_stub))
        _open_profile(allow_back=False)

    def _open_login(selected_language: str) -> None:
        session_state["current_screen"] = "login"
        session_state["language"] = selected_language
        show_login(
            page,
            language=selected_language,
            tokens=_active_tokens(),
            on_verified=_on_otp_verified,
            on_back=_open_language,
        )

    async def _after_launcher() -> None:
        try:
            saved_theme = await asyncio.wait_for(storage.get(THEME_STORAGE_KEY), timeout=1.5)
            if saved_theme in ("light", "dark"):
                session_state["theme_mode"] = saved_theme
                toks = _active_tokens()
                apply_app_theme(page, toks, mode=saved_theme)
                notification_queue._tokens = toks
        except Exception:
            pass
        saved_token, cached_user = await _get_saved_session()
        if saved_token and cached_user is not None and cached_user.get("full_name"):
            session_state["token"] = saved_token
            session_state["user"] = cached_user
            _open_home(cached_user)
            asyncio.create_task(_lazy_refresh_profile())
            asyncio.create_task(_lazy_load_home_notifications())
            return
        if saved_token:
            try:
                status = await fetch_auth_status(saved_token)
                session_state["token"] = saved_token
                if status["is_registered"] and status["user"] is not None:
                    session_state["user"] = status["user"]
                    asyncio.create_task(_save_user_cache(status["user"]))
                    _open_home(status["user"])
                    asyncio.create_task(_lazy_load_home_notifications())
                    return
                user_stub = status["user"] or {
                    "phone_number": status["phone_number"],
                    "language_preference": session_state["language"],
                }
                session_state["user"] = user_stub
                _open_profile(allow_back=False)
                return
            except ApiError as exc:
                if exc.status_code == 401:
                    await _clear_token()
                    _open_language()
                    return
                if session_state["user"] is not None:
                    _open_home(session_state["user"])
                    return

        _open_language()

    async def _on_window_event(e: Any) -> None:
        if getattr(e, "data", None) != "close":
            return
        if not session_state["voice_sync_in_progress"]:
            return
        strings = get_strings(session_state["language"])

        def _keep_open(_e: Any) -> None:
            try:
                page.pop_dialog()
            except Exception:
                pass

        async def _force_exit(_e: Any) -> None:
            sync_task = session_state.get("voice_sync_task")
            if sync_task and not sync_task.done():
                sync_task.cancel()
            session_state["voice_sync_in_progress"] = False
            try:
                page.pop_dialog()
            except Exception:
                pass
            try:
                page.window.prevent_close = False
                await page.window.destroy()
            except Exception:
                pass

        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=THEME.colors.bg,
            title=make_text(
                strings["voice_exit_title"],
                tokens=THEME,
                size=THEME.typography.h3,
                weight=THEME.typography.weight_bold,
                color=THEME.colors.text_primary,
            ),
            content=make_text(
                strings["voice_exit_msg"],
                tokens=THEME,
                size=THEME.typography.body,
                color=THEME.colors.text_secondary,
            ),
            actions=[
                ft.TextButton(
                    content=make_text(
                        strings["voice_exit_close_btn"],
                        tokens=THEME,
                        size=THEME.typography.label,
                        color=THEME.colors.error,
                    ),
                    on_click=lambda e: page.run_task(_force_exit, e),
                ),
                ft.FilledButton(
                    content=make_text(
                        strings["voice_exit_keep_btn"],
                        tokens=THEME,
                        size=THEME.typography.label,
                        color=THEME.colors.bg,
                    ),
                    bgcolor=THEME.colors.accent_purple,
                    on_click=_keep_open,
                ),
            ],
        )
        page.show_dialog(dialog)

    try:
        page.window.on_event = _on_window_event
    except Exception:
        pass

    show_launcher(
        page,
        on_complete=_after_launcher,
        tokens=_active_tokens(),
    )


if __name__ == "__main__":
    sync_web_assets(THEME)
    ft.run(main, assets_dir="assets")
