"""Architecture tests: storage and calculations must not import from the UI layer."""

from pathlib import Path


def test_storage_and_calculations_do_not_import_ui() -> None:
    root = Path(__file__).resolve().parents[1] / "src"
    files = [root / "calculations.py"] + sorted((root / "storage").rglob("*.py"))
    for path in files:
        source = path.read_text(encoding="utf-8")
        assert "src.ui" not in source, f"{path} must not import from src.ui"
        assert "from ui" not in source, f"{path} must not import from ui"


def test_repositories_use_parameterized_sql_only() -> None:
    source = (Path(__file__).resolve().parents[1] / "src" / "storage" / "repositories.py").read_text(encoding="utf-8")
    assert "execute(f" not in source
    assert "executemany(f" not in source
    assert ".format(" not in source
    assert '"%s"' not in source
    assert '"%d"' not in source
