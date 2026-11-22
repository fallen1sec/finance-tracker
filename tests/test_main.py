"""Regression tests for main.py startup."""

import inspect

from main import _page


class _FakePage:
    """A page whose run_task mirrors Flet 1.1.2's coroutine-function check."""

    def run_task(self, handler, *args, **kwargs):
        if not inspect.iscoroutinefunction(handler):
            raise TypeError("handler must be a coroutine function")


def test_run_task_receives_coroutine_function_not_lambda():
    """_page must pass build_page directly so run_task does not raise TypeError."""
    page = _FakePage()
    # ctx is unused by the fake run_task
    _page(page, None)
