"""Delete-holding dialog: confirmation with submit locking.

UI layer only: it talks to the app exclusively through the injected
``submit`` and ``on_done`` callbacks and takes every string from the
formatting module. It never imports the service, storage or provider
layers, and no message ever contains typed values.
"""

import flet as ft

from src.ui.formatting import (
    cancel_button_label,
    delete_button_label,
    delete_confirmation_text,
    delete_holding_dialog_title,
    deleting_label,
    holding_error_text,
)


def build_delete_holding_dialog(
    position_id: str, display_name: str, submit, on_done
) -> ft.AlertDialog:
    """Build the delete-holding confirmation dialog.

    ``position_id`` is passed to ``submit`` on confirm.
    ``display_name`` is the holding's display name shown in the dialog.
    ``submit(position_id)`` is an async callable returning None on success
    or an error code; ``on_done`` is an async callable that refreshes the
    dashboard.

    While a submit runs the Delete button is disabled, a "Deleting..." text
    is shown, and further clicks are ignored; try/finally always restores
    the button. On an error code, show ``holding_error_text(code)`` inline
    and keep the dialog open. On None, close the dialog and await
    ``on_done()``.
    """
    warning_text = ft.Text(
        f"{display_name}\n\n{delete_confirmation_text()}",
        size=14,
    )
    status_text = ft.Text(
        deleting_label(),
        size=12,
        color=ft.Colors.with_opacity(0.7, ft.Colors.ON_SURFACE),
        visible=False,
    )
    error_text = ft.Text("", size=12, color=ft.Colors.RED)

    running = {"state": False}

    delete_button = ft.Button(delete_button_label(), disabled=False, color=ft.Colors.RED)
    cancel_button = ft.Button(cancel_button_label())

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text(delete_holding_dialog_title()),
        content=ft.Column(
            spacing=12,
            width=420,
            tight=True,
            controls=[warning_text, status_text, error_text],
        ),
        actions=[cancel_button, delete_button],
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

    async def on_delete(_event=None) -> None:
        if running["state"]:
            return
        running["state"] = True
        delete_button.disabled = True
        status_text.visible = True
        error_text.value = ""
        _refresh()
        try:
            code = await submit(position_id)
        finally:
            running["state"] = False
            delete_button.disabled = False
            status_text.visible = False
            _refresh()
        if code is not None:
            error_text.value = holding_error_text(code)
            _refresh()
            return
        dialog.open = False
        page = _page_of(dialog)
        if page is not None:
            page.pop_dialog()
        await on_done()

    def on_cancel(_event=None) -> None:
        dialog.open = False
        page = _page_of(dialog)
        if page is not None:
            page.pop_dialog()

    delete_button.on_click = on_delete
    cancel_button.on_click = on_cancel
    return dialog