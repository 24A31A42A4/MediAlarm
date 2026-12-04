"""Shared mobile-first centered layout and input helpers driven by THEME tokens."""

import flet as ft

try:
    from theme import THEME, ThemeTokens, text_style
except ImportError:
    from frontend.theme import THEME, ThemeTokens, text_style


def digits_filter(max_digits: int) -> ft.InputFilter:
    """Allow only digits up to max_digits without rendering a character counter."""
    return ft.InputFilter(
        regex_string=rf"^[0-9]{{0,{max_digits}}}$",
        allow=True,
        replacement_string="",
    )


def build_input_border(tokens: ThemeTokens = THEME) -> dict[ft.ControlState, ft.OutlineInputBorder]:
    """Return consistent default and focused OutlineInputBorder styles from theme tokens."""
    c = tokens.colors
    r = tokens.radius
    sz = tokens.sizes
    return {
        ft.ControlState.DEFAULT: ft.OutlineInputBorder(
            border_radius=r.md,
            side=ft.BorderSide(width=sz.border_width, color=c.border),
        ),
        ft.ControlState.FOCUSED: ft.OutlineInputBorder(
            border_radius=r.md,
            side=ft.BorderSide(width=sz.border_focus_width, color=c.accent_purple),
        ),
    }


def make_text(
    value: str = "",
    *,
    tokens: ThemeTokens = THEME,
    size: int | None = None,
    weight: ft.FontWeight | None = None,
    color: str | None = None,
    visible: bool = True,
    expand: bool | None = None,
    text_align: ft.TextAlign | None = None,
) -> ft.Text:
    """Create a Text control bound to THEME font family, fallbacks, size, and color."""
    t = tokens.typography
    c = tokens.colors
    resolved_size = size if size is not None else t.body
    resolved_weight = weight if weight is not None else t.weight_regular
    resolved_color = color if color is not None else c.text_primary
    return ft.Text(
        value,
        size=resolved_size,
        weight=resolved_weight,
        color=resolved_color,
        font_family=t.font_family,
        style=text_style(
            tokens,
            size=resolved_size,
            weight=resolved_weight,
            color=resolved_color,
        ),
        visible=visible,
        expand=expand,
        text_align=text_align,
    )


def make_brand_logo(tokens: ThemeTokens = THEME) -> ft.Image:
    """Create the compact header MediDrishti AI logo driven by THEME sizes."""
    sz = tokens.sizes
    return ft.Image(
        src="icon.png",
        width=sz.header_logo_size,
        height=sz.header_logo_size,
        fit=ft.BoxFit.CONTAIN,
    )


def make_loading_indicator(
    label: str = "",
    *,
    tokens: ThemeTokens = THEME,
    visible: bool = True,
    inline: bool = False,
) -> ft.Control:
    """Create a theme-consistent animated loading indicator with optional label."""
    c = tokens.colors
    s = tokens.spacing
    sz = tokens.sizes
    t = tokens.typography

    ring = ft.ProgressRing(
        width=sz.loader_size,
        height=sz.loader_size,
        stroke_width=sz.loader_stroke,
        color=c.accent_purple,
    )
    items: list[ft.Control] = [ring]
    if label:
        items.append(
            make_text(
                label,
                tokens=tokens,
                size=t.label,
                weight=t.weight_medium,
                color=c.text_secondary,
            )
        )
    if not inline:
        items.append(
            ft.ProgressBar(
                color=c.accent_purple,
                bgcolor=c.surface,
            )
        )
    inner: ft.Control
    if inline:
        inner = ft.Row(
            controls=items,
            spacing=s.sm,
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
    else:
        inner = ft.Column(
            tight=True,
            controls=items,
            spacing=s.sm,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
        )
    return ft.Container(
        content=inner,
        visible=visible,
        opacity=1.0 if visible else 0.0,
        scale=ft.Scale(scale=1.0 if visible else 0.92),
        animate_opacity=ft.Animation(duration=250, curve=ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(duration=250, curve=ft.AnimationCurve.EASE_OUT_CUBIC),
        padding=ft.Padding.symmetric(vertical=s.xs),
    )


_PAGE_LOADER_DATA_KEY = "_medidrishti_page_loader"


def hide_page_loader(page: ft.Page) -> None:
    """Remove any active page-level loading overlay from page.overlay."""
    overlays = getattr(page, "overlay", None)
    if not isinstance(overlays, list):
        return
    to_remove = [
        ctrl for ctrl in overlays if getattr(ctrl, "data", None) == _PAGE_LOADER_DATA_KEY
    ]
    for ctrl in to_remove:
        overlays.remove(ctrl)
    if to_remove:
        page.update()


def show_page_loader(
    page: ft.Page,
    label: str = "",
    *,
    tokens: ThemeTokens = THEME,
) -> None:
    """Display an animated centered loading overlay across the current page."""
    hide_page_loader(page)
    overlays = getattr(page, "overlay", None)
    if not isinstance(overlays, list):
        return
    c = tokens.colors
    s = tokens.spacing
    r = tokens.radius
    sz = tokens.sizes
    overlay = ft.Container(
        data=_PAGE_LOADER_DATA_KEY,
        bgcolor=ft.Colors.with_opacity(0.85, c.bg),
        expand=True,
        alignment=ft.Alignment.CENTER,
        animate_opacity=ft.Animation(duration=200, curve=ft.AnimationCurve.EASE_OUT),
        content=ft.Container(
            bgcolor=c.bg,
            border=ft.Border.all(width=sz.border_width, color=c.border),
            border_radius=r.lg,
            padding=ft.Padding.all(s.lg),
            width=sz.cta_max_width,
            content=make_loading_indicator(label, tokens=tokens, visible=True, inline=False),
        ),
    )
    overlays.append(overlay)
    page.update()


def make_theme_toggle_button(
    page: ft.Page,
    *,
    tokens: ThemeTokens = THEME,
) -> ft.IconButton | None:
    """Return a top-right light/dark mode toggle button when page.data['on_toggle_theme'] is set."""
    data = getattr(page, "data", None)
    on_toggle = data.get("on_toggle_theme") if isinstance(data, dict) else None
    if on_toggle is None:
        return None
    is_dark = getattr(page, "theme_mode", ft.ThemeMode.LIGHT) == ft.ThemeMode.DARK
    return ft.IconButton(
        icon=ft.Icons.LIGHT_MODE_OUTLINED if is_dark else ft.Icons.DARK_MODE_OUTLINED,
        icon_color=tokens.colors.text_secondary,
        icon_size=tokens.sizes.icon_md,
        on_click=lambda _e: on_toggle(),
    )


def render_centered_mobile_form(
    page: ft.Page,
    controls: list[ft.Control],
    tokens: ThemeTokens = THEME,
) -> None:
    """Render a vertically and horizontally centered mobile-width form on the page."""
    c = tokens.colors
    s = tokens.spacing
    sz = tokens.sizes

    page.bgcolor = c.bg
    page.padding = 0
    page.vertical_alignment = ft.MainAxisAlignment.CENTER
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    card = ft.Container(
        max_width=sz.form_max_width,
        padding=ft.Padding.symmetric(horizontal=s.lg, vertical=s.lg),
        content=ft.Column(
            tight=True,
            spacing=s.md,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=controls,
        ),
    )

    page.appbar = None
    page.navigation_bar = None
    page.bottom_appbar = None
    page.floating_action_button = None
    page.controls.clear()

    centered = ft.Container(
        bgcolor=c.bg,
        alignment=ft.Alignment.CENTER,
        expand=True,
        content=card,
    )
    toggle_btn = make_theme_toggle_button(page, tokens=tokens)
    if toggle_btn is not None:
        page.add(
            ft.Stack(
                expand=True,
                controls=[
                    centered,
                    ft.Container(
                        right=s.md,
                        top=s.md,
                        content=toggle_btn,
                    ),
                ],
            )
        )
    else:
        page.add(centered)
    page.update()
