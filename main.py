"""Unified cross-platform entry point for the Finance Tracker."""

import asyncio
import logging
import sys

import flet as ft

from src.app_context import AppContext, build_context
from src.errors import FinanceTrackerError
from src.services.portfolio_service import PortfolioService
from src.ui.dashboard import build_dashboard

logger = logging.getLogger(__name__)


def _setup_logging() -> None:
    """Configure console logging for the application."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


async def build_page(page: ft.Page, ctx: AppContext) -> None:
    """Load market data and render the dashboard onto ``page``."""
    if ctx.config_error:
        page.banner = ft.Banner(
            bgcolor=ft.Colors.AMBER_100,
            leading=ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=ft.Colors.AMBER),
            title="Configuration problem",
            content=ft.Text(
                f"{ctx.config_error} Using default settings. "
                "Your config file was left unchanged."
            ),
            actions=[
                ft.Button("Dismiss", on_click=lambda _: page.close(page.banner))
            ],
        )
        page.open(page.banner)

    positions = ctx.portfolio_repo.list()
    if positions:
        logger.info("loaded %d positions from database", len(positions))

    # Show loading state
    loading_indicator = ft.Column(
        alignment=ft.MainAxisAlignment.CENTER,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.ProgressRing(),
            ft.Text("Loading prices...", size=16, color=ft.Colors.with_opacity(0.7, ft.Colors.ON_SURFACE)),
        ],
    )
    page.add(loading_indicator)

    # Refresh prices off the main thread
    service = PortfolioService(ctx.provider, cache=ctx.cache)
    try:
        views = await asyncio.to_thread(service.refresh_positions, positions)
    except Exception as exc:
        logger.exception("Failed to refresh prices")
        page.controls.clear()
        page.add(ft.Text(f"Error loading prices: {exc}", color=ft.Colors.RED))
        return

    # Replace loading indicator with dashboard
    page.controls.clear()
    page.add(build_dashboard(views))


def _page(page: ft.Page, ctx: AppContext) -> None:
    """Load market data and render the dashboard onto ``page``.

    Extracted from ``run_app`` so it can be tested directly; behaviour is
    unchanged.
    """
    page.run_task(build_page, page, ctx)


def run_app() -> int:
    """Top-level entry point. Returns a zero exit code on success."""
    _setup_logging()
    ctx = None
    try:
        ctx = build_context()
    except FinanceTrackerError as exc:
        logger.error("Finance Tracker failed to start: %s", exc)
        return 1

    try:
        ft.run(lambda page: _page(page, ctx))
    except FinanceTrackerError as exc:
        logger.error("Finance Tracker failed: %s", exc)
        return 1
    except Exception:
        logger.exception("Finance Tracker failed to start unexpectedly")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run_app())