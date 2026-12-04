"""Unified cross-platform entry point for the Finance Tracker."""

import argparse
import asyncio
import logging
import sys
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import flet as ft

from src.app_context import AppContext, build_context
from src.errors import FinanceTrackerError, StorageError
from src.models import AssetPosition, AssetType
from src.services.holding_service import (
    HoldingEdit,
    HoldingInput,
    HoldingValidationError,
    update_holding,
    verify_and_add_holding,
    delete_holding,
)
from src.services.portfolio_service import PortfolioService
from src.services.snapshot_service import record_daily_snapshot
from src.storage import db
from src.storage.repositories import PortfolioRepo
from src.ui.add_holding_dialog import build_add_holding_dialog
from src.ui.dashboard import build_dashboard
from src.ui.edit_holding_dialog import build_edit_holding_dialog
from src.ui.delete_holding_dialog import build_delete_holding_dialog
from src.ui.formatting import config_error_text

logger = logging.getLogger(__name__)

DEMO_POSITIONS: list[AssetPosition] = [
    AssetPosition(
        id="RELIANCE.NS",
        asset_type=AssetType.STOCK,
        name="Reliance Industries",
        # ~10 shares bought around 1,150 vs ~1,380 market price
        invested_amount=Decimal("11500.00"),
        quantity=Decimal("10"),
    ),
    AssetPosition(
        id="TCS.NS",
        asset_type=AssetType.STOCK,
        name="Tata Consultancy Services",
        # ~5 shares bought around 2,600 vs ~3,100 market price
        invested_amount=Decimal("13000.00"),
        quantity=Decimal("5"),
    ),
    AssetPosition(
        id="HDFCBANK.NS",
        asset_type=AssetType.STOCK,
        name="HDFC Bank",
        # ~20 shares bought around 1,450 vs ~1,800 market price
        invested_amount=Decimal("29000.00"),
        quantity=Decimal("20"),
    ),
    AssetPosition(
        id="BTC-INR",
        asset_type=AssetType.CRYPTO,
        name="Bitcoin",
        # 0.01 BTC bought around 46.00 Lakh vs ~57.00 Lakh market price
        invested_amount=Decimal("46000.00"),
        quantity=Decimal("0.01"),
    ),
    AssetPosition(
        id="MUMBAI-APT",
        asset_type=AssetType.REAL_ESTATE,
        name="Apartment (Mumbai)",
        invested_amount=Decimal("5000000.00"),
        current_value=Decimal("7500000.00"),
    ),
    AssetPosition(
        id="EMERGENCY",
        asset_type=AssetType.SAVINGS,
        name="Emergency Fund",
        invested_amount=Decimal("300000.00"),
        current_value=Decimal("300000.00"),
    ),
    AssetPosition(
        id="INFY.NS",
        asset_type=AssetType.STOCK,
        name="Infosys",
        invested_amount=Decimal("80000.00"),
        quantity=None,
    ),
]


def seed_demo_positions(db_path: Path) -> None:
    """Insert sample positions into the demo database only."""
    repo = PortfolioRepo(db_path)
    for position in DEMO_POSITIONS:
        repo.save(position)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Finance Tracker")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run in demo mode with sample data in a temporary directory.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use the mock price provider instead of the live Yahoo provider.",
    )
    return parser.parse_args(argv)


def _setup_logging() -> None:
    """Configure console logging for the application."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


async def build_page(page: ft.Page, ctx: AppContext, demo_mode: bool = False, mock_mode: bool = False) -> None:
    """Load the dashboard; config error is rendered inside load_dashboard."""
    await load_dashboard(page, ctx, demo_mode, mock_mode)


async def load_dashboard(page: ft.Page, ctx: AppContext, demo_mode: bool = False, mock_mode: bool = False) -> None:
    """(Re)load market data and render the dashboard onto ``page``.

    Split out of ``build_page`` so the dialog's on_saved can re-run it;
    it clears the page before showing the loading indicator.
    """
    page.controls.clear()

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
        if not demo_mode and not mock_mode:
            # Real runs record one daily snapshot; demo and mock data must
            # never reach the snapshots table.
            await asyncio.to_thread(
                record_daily_snapshot, views, ctx.snapshot_repo, date.today()
            )
    except Exception as exc:
        logger.exception("Failed to refresh prices")
        page.controls.clear()
        page.add(ft.Text(f"Error loading prices: {exc}", color=ft.Colors.RED))
        return

    # Replace loading indicator with dashboard
    page.controls.clear()
    page.add(
        build_dashboard(
            views,
            demo_mode=demo_mode,
            mock_mode=mock_mode,
            on_add_holding=None if mock_mode else make_on_add_holding(page, ctx, demo_mode, mock_mode),
            on_edit_holding=None if mock_mode else make_on_edit_holding(page, ctx, demo_mode, mock_mode),
            on_delete_holding=None if mock_mode else make_on_delete_holding(page, ctx, demo_mode, mock_mode),
        )
    )

    # Render config error warning at the top if present (after dashboard so it survives)
    if ctx.config_error:
        page.add(ft.Text(config_error_text(ctx.config_error), color=ft.Colors.AMBER, size=14))


async def _run_holding_action(fn, *args, action: str = "holding action") -> str | None:
    """Run a holding action via asyncio.to_thread and map exceptions to error codes.

    Returns None on success, otherwise a stable error code. The three
    exception mappings are the only ones allowed in this module.
    """
    try:
        await asyncio.to_thread(fn, *args)
    except HoldingValidationError as exc:
        return exc.message
    except StorageError:
        return "save_failed"
    except Exception as exc:
        logger.error("%s failed: %s", action, type(exc).__name__)
        return "unexpected_error"
    return None


def make_add_holding_submit(ctx: AppContext):
    """Build the async submit callback for the add-holding dialog.

    Returns None when the holding was saved, otherwise a stable error
    code.
    """

    async def submit(symbol: str, quantity: str, invested: str, name: str) -> str | None:
        raw = HoldingInput(symbol=symbol, quantity=quantity, invested=invested, name=name)
        return await _run_holding_action(
            verify_and_add_holding, raw, ctx.portfolio_repo, ctx.provider,
            action="add holding",
        )

    return submit


def make_edit_holding_submit(ctx: AppContext):
    """Build the async submit callback for the edit-holding dialog."""

    async def submit(position_id: str, quantity: str, invested: str, name: str) -> str | None:
        edit = HoldingEdit(quantity=quantity, invested=invested, name=name)
        return await _run_holding_action(
            update_holding, position_id, edit, ctx.portfolio_repo,
            action="edit holding",
        )

    return submit


def make_delete_holding_submit(ctx: AppContext):
    """Build the async submit callback for the delete-holding dialog."""

    async def submit(position_id: str) -> str | None:
        return await _run_holding_action(
            delete_holding, position_id, ctx.portfolio_repo,
            action="delete holding",
        )

    return submit


def make_on_add_holding(page: ft.Page, ctx: AppContext, demo_mode: bool, mock_mode: bool):
    """Callback that opens the add-holding dialog and reloads on save."""
    submit = make_add_holding_submit(ctx)

    def open_dialog() -> None:
        async def on_saved() -> None:
            await load_dashboard(page, ctx, demo_mode, mock_mode)

        page.show_dialog(build_add_holding_dialog(submit, on_saved))

    return open_dialog


def make_on_edit_holding(page: ft.Page, ctx: AppContext, demo_mode: bool, mock_mode: bool):
    """Callback that opens the edit-holding dialog for a position and reloads on save."""
    submit = make_edit_holding_submit(ctx)

    def open_dialog(position) -> None:
        async def on_saved() -> None:
            await load_dashboard(page, ctx, demo_mode, mock_mode)

        page.show_dialog(
            build_edit_holding_dialog(
                symbol_text=position.id,
                quantity=format(position.quantity, "f") if position.quantity is not None else "",
                invested=format(position.invested_amount, "f"),
                name=position.name,
                submit=submit,
                on_saved=on_saved,
            )
        )

    return open_dialog


def make_on_delete_holding(page: ft.Page, ctx: AppContext, demo_mode: bool, mock_mode: bool):
    """Callback that opens the delete-holding dialog for a position and reloads on save."""
    submit = make_delete_holding_submit(ctx)

    def open_dialog(position) -> None:
        async def on_done() -> None:
            await load_dashboard(page, ctx, demo_mode, mock_mode)

        page.show_dialog(
            build_delete_holding_dialog(
                position_id=position.id,
                display_name=position.name,
                submit=submit,
                on_done=on_done,
            )
        )

    return open_dialog


def _page(page: ft.Page, ctx: AppContext, demo_mode: bool = False, mock_mode: bool = False) -> None:
    """Load market data and render the dashboard onto ``page``.

    Extracted from ``run_app`` so it can be tested directly; behaviour is
    unchanged.
    """
    page.run_task(build_page, page, ctx, demo_mode, mock_mode)


def run_app() -> int:
    """Top-level entry point. Returns a zero exit code on success."""
    _setup_logging()
    args = parse_args()

    ctx = None
    demo_mode = False
    try:
        provider_name = "mock" if args.mock else "yahoo"
        if args.demo:
            # Demo mode: everything lives in a temporary directory; the real
            # database and config are never touched. Demo uses yahoo unless
            # --mock is also given.
            temp_dir = Path(tempfile.mkdtemp(prefix="finance-tracker-demo-"))
            db_path = temp_dir / "finance_tracker.db"
            config_path = temp_dir / "config.toml"
            ctx = build_context(
                db_path=db_path,
                config_path=config_path,
                demo_mode=True,
                provider_name=provider_name,
            )
            demo_mode = True
            seed_demo_positions(db_path)
            logger.info("demo mode: sample positions loaded into %s", db_path)
        else:
            ctx = build_context(provider_name=provider_name)
    except FinanceTrackerError as exc:
        logger.error("Finance Tracker failed to start: %s", exc)
        return 1

    try:
        ft.run(lambda page: _page(page, ctx, demo_mode, provider_name == "mock"))
    except FinanceTrackerError as exc:
        logger.error("Finance Tracker failed: %s", exc)
        return 1
    except Exception:
        logger.exception("Finance Tracker failed to start unexpectedly")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run_app())