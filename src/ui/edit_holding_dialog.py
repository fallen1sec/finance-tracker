"""Edit-holding dialog: prefilled form with submit locking.

UI layer only: it talks to the app exclusively through the injected
``submit`` and ``on_saved`` callbacks and takes every string from the
formatting module. It never imports the service, storage or provider
layers, and no message ever contains typed values.
"""

import flet as ft

from src.ui.formatting import (
    cancel_button_label,
    edit_holding_dialog_title,
    holding_error_text,
    invested_field_label,
    name_field_label,
    quantity_field_label,
    save_button_label,
    symbol_field_label,
)


def build_edit_holding_dialog(
    symbol_text: str,
    quantity: str,
    invested: str,
    name: str,
    submit,
    on_saved,
) -> ft.AlertDialog:
    """Build the edit-holding dialog.

    ``symbol_text`` is shown as read-only text (not a field).
    ``quantity``/``invested``/``name`` are prefilled strings (empty if None).
    ``submit(position_id, quantity, invested, name)`` is an async callable
    returning None on success or an error code; ``on_saved`` is an async
    callable that refreshes the dashboard.

    While a submit runs the Save button is disabled, and further clicks are
    ignored; try/finally always restores the button. No "Checking price..."
    text because edit makes no price check.
    """
    quantity_field = ft.TextField(label=quantity_field_label(), value=quantity)
    invested_field = ft.TextField(label=invested_field_label(), value=invested)
    name_field = ft.TextField(label=name_field_label(), value=name)
    error_text = ft.Text("", size=12, color=ft.Colors.RED)

    running = {"state": False}

    save_button = ft.Button(save_button_label(), disabled=False)
    cancel_button = ft.Button(cancel_button_label())

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text(edit_holding_dialog_title()),
        content=ft.Column(
            spacing=12,
            width=420,
            tight=True,
            controls=[
                ft.Text(f"Symbol: {symbol_text}", size=14, weight=ft.FontWeight.BOLD),
                quantity_field,
                invested_field,
                name_field,
                error_text,
            ],
        ),
        actions=[cancel_button, save_button],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def _page_of(control) -> ft.Page | None:
        """Return the page a control is attached to, or None if unattached."""
        parent = control.parent
        while parent is not None:
            if isinstance(parent, ft.Page):
                return parent
            parent = parent.parent
        return None

    def _refresh() -> None:
        page = _page_of(dialog)
        if page is not None:
            page.update()

    async def on_save(_event=None) -> None:
        if running["state"]:
            return
        running["state"] = True
        save_button.disabled = True
        error_text.value = ""
        _refresh()
        try:
            code = await submit(
                symbol_text,
                quantity_field.value or "",
                invested_field.value or "",
                name_field.value or "",
            )
        finally:
            running["state"] = False
            save_button.disabled = False
            _refresh()
        if code is not None:
            # Keep the typed values; show wording only, never the values.
            error_text.value = holding_error_text(code)
            _refresh()
            return
        dialog.open = False
        page = _page_of(dialog)
        if page is not None:
            page.pop_dialog()
        await on_saved()

    def on_cancel(_event=None) -> None:
        dialog.open = False
        page = _page_of(dialog)
        if page is not None:
            page.pop_dialog()

    save_button.on_click = on_save
    cancel_button.on_click = on_cancel
    return dialog