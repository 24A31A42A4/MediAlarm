"""Medicine photo capture (camera) and multi-select (gallery) flow in frontend state."""

import inspect
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any, Optional

import flet as ft
import flet_camera as fc
from PIL import Image, ImageOps, UnidentifiedImageError

try:
    from components.layout import make_text
    from services.api import ApiError
    from services.i18n import DEFAULT_LANGUAGE, get_strings
    from theme import THEME, ThemeTokens
except ImportError:
    from frontend.components.layout import make_text
    from frontend.services.api import ApiError
    from frontend.services.i18n import DEFAULT_LANGUAGE, get_strings
    from frontend.theme import THEME, ThemeTokens


def _normalize_preview_bytes(raw_bytes: bytes, max_dim: int = 300) -> bytes:
    """Create lightweight, EXIF-oriented RGB JPEG bytes for reliable thumbnail rendering."""
    try:
        with Image.open(BytesIO(raw_bytes)) as opened:
            oriented = ImageOps.exif_transpose(opened)
            if oriented.mode in ("RGBA", "LA") or (
                oriented.mode == "P" and "transparency" in oriented.info
            ):
                rgba = oriented.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                rgb = bg
            else:
                rgb = oriented.convert("RGB") if oriented.mode != "RGB" else oriented
            rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            out = BytesIO()
            rgb.save(out, format="JPEG", quality=82)
            return out.getvalue()
    except (UnidentifiedImageError, OSError):
        return raw_bytes


def _extract_file_image(picked: Any) -> Optional[dict[str, Any]]:
    """Extract image bytes or path from a Flet FilePickerFile into frontend state."""
    data = getattr(picked, "bytes", None)
    path = getattr(picked, "path", None)
    name = getattr(picked, "name", None) or "photo.jpg"
    if not data and path:
        try:
            data = Path(path).read_bytes()
        except OSError:
            data = None
    if not data and not path:
        return None
    preview_bytes = _normalize_preview_bytes(data) if data else None
    return {
        "source": "gallery",
        "name": name,
        "bytes": data,
        "preview_bytes": preview_bytes,
        "path": path,
    }


def _photo_src(item: dict[str, Any]) -> str | bytes:
    """Return bytes or path suitable for ft.Image(src=...)."""
    if item.get("preview_bytes"):
        return item["preview_bytes"]
    if item.get("bytes"):
        return item["bytes"]
    return item.get("path") or ""


async def _pick_gallery_images(
    file_picker: ft.FilePicker,
    photos: list[dict[str, Any]],
) -> int:
    """Open multi-image gallery picker and append newly picked images to photos."""
    picked_files = await file_picker.pick_files(
        file_type=ft.FilePickerFileType.IMAGE,
        allow_multiple=True,
        with_data=True,
    )
    added = 0
    for item in picked_files or []:
        entry = _extract_file_image(item)
        if entry is not None:
            photos.append(entry)
            added += 1
    return added


def open_scan_source_sheet(
    page: ft.Page,
    *,
    photos: list[dict[str, Any]],
    file_picker: ft.FilePicker,
    language: str = DEFAULT_LANGUAGE,
    tokens: ThemeTokens = THEME,
    on_submit: Optional[Callable[[list[dict[str, Any]]], Any]] = None,
    on_done: Optional[Callable[[], Any]] = None,
) -> None:
    """Ask user to allow camera capture or pick existing images from the phone."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography
    strings = get_strings(language)

    async def _on_choose_camera(_e: Any) -> None:
        page.pop_dialog()
        show_camera_capture(
            page,
            photos=photos,
            file_picker=file_picker,
            language=language,
            tokens=tokens,
            on_submit=on_submit,
            on_done=on_done,
        )

    async def _on_choose_gallery(_e: Any) -> None:
        page.pop_dialog()
        added = await _pick_gallery_images(file_picker, photos)
        if added > 0 or photos:
            show_selected_photos(
                page,
                photos=photos,
                file_picker=file_picker,
                language=language,
                tokens=tokens,
                on_submit=on_submit,
                on_done=on_done,
            )

    button_shape = ft.RoundedRectangleBorder(radius=r.md)

    sheet = ft.BottomSheet(
        bgcolor=c.bg,
        show_drag_handle=True,
        use_safe_area=True,
        content=ft.Container(
            max_width=sz.mobile_max_width,
            padding=ft.Padding.symmetric(horizontal=s.lg, vertical=s.md),
            content=ft.Column(
                tight=True,
                spacing=s.md,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    make_text(
                        strings["scan_source_title"],
                        tokens=tokens,
                        size=t.h2,
                        weight=t.weight_bold,
                        color=c.text_primary,
                    ),
                    make_text(
                        strings["scan_source_desc"],
                        tokens=tokens,
                        size=t.label,
                        color=c.text_secondary,
                    ),
                    ft.Row(
                        controls=[
                            ft.FilledButton(
                                icon=ft.Icons.CAMERA_ALT,
                                icon_color=c.bg,
                                content=make_text(
                                    strings["use_camera_btn"],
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
                                on_click=_on_choose_camera,
                            )
                        ]
                    ),
                    ft.Row(
                        controls=[
                            ft.OutlinedButton(
                                icon=ft.Icons.PHOTO_LIBRARY,
                                icon_color=c.text_primary,
                                content=make_text(
                                    strings["choose_gallery_btn"],
                                    tokens=tokens,
                                    size=t.body,
                                    weight=t.weight_medium,
                                    color=c.text_primary,
                                ),
                                height=sz.button_secondary_height,
                                expand=True,
                                style=ft.ButtonStyle(
                                    color=c.text_primary,
                                    side=ft.BorderSide(width=sz.border_width, color=c.border),
                                    shape=button_shape,
                                ),
                                on_click=_on_choose_gallery,
                            )
                        ]
                    ),
                ],
            ),
        ),
    )
    page.show_dialog(sheet)


def show_camera_capture(
    page: ft.Page,
    *,
    photos: list[dict[str, Any]],
    file_picker: ft.FilePicker,
    language: str = DEFAULT_LANGUAGE,
    tokens: ThemeTokens = THEME,
    on_submit: Optional[Callable[[list[dict[str, Any]]], Any]] = None,
    on_done: Optional[Callable[[], Any]] = None,
) -> None:
    """Render live camera capture with Retake / Confirm and gallery fallback."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography
    strings = get_strings(language)

    captured: dict[str, Optional[bytes]] = {"bytes": None}

    camera = fc.Camera(left=0, top=0, right=0, bottom=0, preview_enabled=True)
    captured_preview = ft.Image(
        src=b"",
        left=0,
        top=0,
        right=0,
        bottom=0,
        fit=ft.BoxFit.CONTAIN,
        error_content=ft.Icon(ft.Icons.BROKEN_IMAGE, size=sz.icon_md, color=c.text_secondary),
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

    button_shape = ft.RoundedRectangleBorder(radius=r.md)

    capture_button = ft.FilledButton(
        icon=ft.Icons.CAMERA_ALT,
        icon_color=c.bg,
        content=make_text(
            strings["capture_btn"],
            tokens=tokens,
            size=t.body,
            weight=t.weight_medium,
            color=c.bg,
        ),
        bgcolor=c.accent_purple,
        color=c.bg,
        height=sz.button_height,
        expand=True,
        disabled=True,
        style=ft.ButtonStyle(shape=button_shape),
    )

    retake_button = ft.OutlinedButton(
        content=make_text(
            strings["retake_btn"],
            tokens=tokens,
            size=t.body,
            weight=t.weight_medium,
            color=c.text_primary,
        ),
        height=sz.button_secondary_height,
        expand=True,
        style=ft.ButtonStyle(
            color=c.text_primary,
            side=ft.BorderSide(width=sz.border_width, color=c.border),
            shape=button_shape,
        ),
    )

    confirm_button = ft.FilledButton(
        icon=ft.Icons.CHECK,
        icon_color=c.bg,
        content=make_text(
            strings["confirm_btn"],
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

    fallback_gallery_btn = ft.OutlinedButton(
        icon=ft.Icons.PHOTO_LIBRARY,
        icon_color=c.text_primary,
        content=make_text(
            strings["choose_gallery_btn"],
            tokens=tokens,
            size=t.body,
            weight=t.weight_medium,
            color=c.text_primary,
        ),
        height=sz.button_secondary_height,
        expand=True,
        style=ft.ButtonStyle(
            color=c.text_primary,
            side=ft.BorderSide(width=sz.border_width, color=c.border),
            shape=button_shape,
        ),
    )

    capture_row = ft.Row(controls=[capture_button])
    review_row = ft.Row(spacing=s.sm, visible=False, controls=[retake_button, confirm_button])
    fallback_row = ft.Row(visible=False, controls=[fallback_gallery_btn])

    async def _handle_back(_e: Any) -> None:
        if photos:
            show_selected_photos(
                page,
                photos=photos,
                file_picker=file_picker,
                language=language,
                tokens=tokens,
                on_submit=on_submit,
                on_done=on_done,
            )
            return
        if on_done is not None:
            result = on_done()
            if inspect.isawaitable(result):
                await result

    async def _on_capture(_e: Any) -> None:
        try:
            img_bytes = await camera.take_picture()
        except Exception:
            error_text.value = strings["camera_unavailable_error"]
            error_text.visible = True
            fallback_row.visible = True
            page.update()
            return

        captured["bytes"] = img_bytes
        captured_preview.src = _normalize_preview_bytes(img_bytes, max_dim=800)
        captured_preview.visible = True
        camera.visible = False
        capture_row.visible = False
        review_row.visible = True
        error_text.visible = False
        page.update()

    def _on_retake(_e: Any) -> None:
        captured["bytes"] = None
        captured_preview.src = b""
        captured_preview.visible = False
        camera.visible = True
        capture_row.visible = True
        review_row.visible = False
        page.update()

    def _on_confirm(_e: Any) -> None:
        if captured["bytes"]:
            photos.append(
                {
                    "source": "camera",
                    "name": f"capture_{len(photos) + 1}.jpg",
                    "bytes": captured["bytes"],
                    "preview_bytes": _normalize_preview_bytes(captured["bytes"], max_dim=400),
                    "path": None,
                }
            )
        show_selected_photos(
            page,
            photos=photos,
            file_picker=file_picker,
            language=language,
            tokens=tokens,
            on_submit=on_submit,
            on_done=on_done,
        )

    async def _on_fallback_gallery(_e: Any) -> None:
        added = await _pick_gallery_images(file_picker, photos)
        if added > 0 or photos:
            show_selected_photos(
                page,
                photos=photos,
                file_picker=file_picker,
                language=language,
                tokens=tokens,
                on_submit=on_submit,
                on_done=on_done,
            )

    capture_button.on_click = _on_capture
    retake_button.on_click = _on_retake
    confirm_button.on_click = _on_confirm
    fallback_gallery_btn.on_click = _on_fallback_gallery

    top_bar = ft.Row(
        spacing=s.sm,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.IconButton(
                icon=ft.Icons.ARROW_BACK,
                icon_color=c.text_primary,
                icon_size=sz.icon_md,
                on_click=_handle_back,
            ),
            make_text(
                strings["use_camera_btn"],
                tokens=tokens,
                size=t.h2,
                weight=t.weight_bold,
                color=c.text_primary,
            ),
        ],
    )

    preview_box = ft.Container(
        expand=True,
        border_radius=r.lg,
        bgcolor=c.surface,
        border=ft.Border.all(width=sz.border_width, color=c.border),
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        content=ft.Stack(fit=ft.StackFit.EXPAND, controls=[camera, captured_preview]),
    )

    page.bgcolor = c.bg
    page.padding = 0
    page.vertical_alignment = ft.MainAxisAlignment.START
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    body = ft.Container(
        max_width=sz.mobile_max_width,
        expand=True,
        padding=ft.Padding.symmetric(horizontal=s.md, vertical=s.sm),
        content=ft.Column(
            expand=True,
            spacing=s.sm,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                top_bar,
                preview_box,
                error_text,
                capture_row,
                review_row,
                fallback_row,
            ],
        ),
    )

    page.controls.clear()
    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Container(
                bgcolor=c.bg,
                alignment=ft.Alignment.TOP_CENTER,
                expand=True,
                content=body,
            ),
        )
    )
    page.update()

    async def _init_camera() -> None:
        try:
            cameras = await camera.get_available_cameras()
            if not cameras:
                raise RuntimeError("No cameras available")
            chosen = next(
                (cam for cam in cameras if cam.lens_direction == fc.CameraLensDirection.BACK),
                cameras[0],
            )
            await camera.initialize(
                description=chosen,
                resolution_preset=fc.ResolutionPreset.HIGH,
                enable_audio=False,
            )
            capture_button.disabled = False
        except Exception:
            error_text.value = strings["camera_unavailable_error"]
            error_text.visible = True
            capture_row.visible = False
            fallback_row.visible = True
        page.update()

    page.run_task(_init_camera)


def show_selected_photos(
    page: ft.Page,
    *,
    photos: list[dict[str, Any]],
    file_picker: ft.FilePicker,
    language: str = DEFAULT_LANGUAGE,
    tokens: ThemeTokens = THEME,
    on_submit: Optional[Callable[[list[dict[str, Any]]], Any]] = None,
    on_done: Optional[Callable[[], Any]] = None,
) -> None:
    """Display selected/captured photos in frontend state and upload on Done."""
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    t = tokens.typography
    strings = get_strings(language)

    error_text = make_text(
        "",
        tokens=tokens,
        size=t.label,
        weight=t.weight_medium,
        color=c.error,
        visible=False,
    )

    async def _handle_back(_e: Any) -> None:
        if on_done is not None:
            result = on_done()
            if inspect.isawaitable(result):
                await result

    async def _handle_done(_e: Any) -> None:
        error_text.visible = False
        if photos and on_submit is not None:
            add_another_btn.disabled = True
            done_btn.disabled = True
            page.update()
            try:
                result = on_submit(photos)
                if inspect.isawaitable(result):
                    await result
            except ApiError as exc:
                add_another_btn.disabled = False
                done_btn.disabled = False
                detail = f"HTTP {exc.status_code}" if exc.status_code else str(exc)
                error_text.value = f"{strings['network_error']} ({detail})"
                error_text.visible = True
                page.update()
                return

        await _handle_back(_e)

    title_text = make_text(
        strings["selected_photos_title"].format(count=len(photos)),
        tokens=tokens,
        size=t.h2,
        weight=t.weight_bold,
        color=c.text_primary,
    )

    thumbs_row = ft.Row(wrap=True, spacing=s.sm, run_spacing=s.sm)
    empty_hint = make_text(
        strings["no_photos_hint"],
        tokens=tokens,
        size=t.label,
        color=c.text_secondary,
        visible=not photos,
    )

    def _rebuild_thumbs() -> None:
        title_text.value = strings["selected_photos_title"].format(count=len(photos))
        empty_hint.visible = not photos
        thumbs_row.controls.clear()

        for idx, item in enumerate(photos):
            remove_btn = ft.Container(
                width=sz.remove_badge_size,
                height=sz.remove_badge_size,
                border_radius=sz.remove_badge_size // 2,
                bgcolor=c.text_primary,
                alignment=ft.Alignment.CENTER,
                right=s.xs,
                top=s.xs,
                ink=True,
                on_click=lambda _e, i=idx: _remove_at(i),
                content=ft.Icon(ft.Icons.CLOSE, size=t.caption, color=c.bg),
            )
            thumb = ft.Container(
                width=sz.thumb_size,
                height=sz.thumb_size,
                border_radius=r.md,
                bgcolor=c.surface,
                border=ft.Border.all(width=sz.border_width, color=c.border),
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                content=ft.Stack(
                    fit=ft.StackFit.EXPAND,
                    controls=[
                        ft.Image(
                            src=_photo_src(item),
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
                        ),
                        remove_btn,
                    ],
                ),
            )
            thumbs_row.controls.append(thumb)

    def _remove_at(index: int) -> None:
        if 0 <= index < len(photos):
            photos.pop(index)
            _rebuild_thumbs()
            page.update()

    _rebuild_thumbs()

    button_shape = ft.RoundedRectangleBorder(radius=r.md)

    add_another_btn = ft.OutlinedButton(
        icon=ft.Icons.ADD,
        icon_color=c.accent_purple,
        content=make_text(
            strings["add_another_btn"],
            tokens=tokens,
            size=t.body,
            weight=t.weight_medium,
            color=c.accent_purple,
        ),
        height=sz.button_secondary_height,
        expand=True,
        style=ft.ButtonStyle(
            color=c.accent_purple,
            side=ft.BorderSide(width=sz.border_width, color=c.accent_purple),
            shape=button_shape,
        ),
        on_click=lambda _e: open_scan_source_sheet(
            page,
            photos=photos,
            file_picker=file_picker,
            language=language,
            tokens=tokens,
            on_submit=on_submit,
            on_done=on_done,
        ),
    )

    done_btn = ft.FilledButton(
        content=make_text(
            strings["done_btn"],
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
        on_click=_handle_done,
    )

    top_bar = ft.Row(
        spacing=s.sm,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.IconButton(
                icon=ft.Icons.ARROW_BACK,
                icon_color=c.text_primary,
                icon_size=sz.icon_md,
                on_click=_handle_back,
            ),
            title_text,
        ],
    )

    page.bgcolor = c.bg
    page.padding = 0
    page.vertical_alignment = ft.MainAxisAlignment.START
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    body = ft.Container(
        max_width=sz.mobile_max_width,
        padding=ft.Padding.symmetric(horizontal=s.lg, vertical=s.md),
        content=ft.Column(
            tight=True,
            spacing=s.md,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                top_bar,
                empty_hint,
                thumbs_row,
                error_text,
                ft.Row(controls=[add_another_btn]),
                ft.Row(controls=[done_btn]),
            ],
        ),
    )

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
