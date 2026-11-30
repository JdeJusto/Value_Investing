"""Portfolio persistence: load and save a Portfolio from a JSON file."""

import json
import os
import tempfile
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path

from backend.portfolio.models import Portfolio


class PortfolioRepository(ABC):
    @abstractmethod
    def load(self) -> Portfolio:
        """The stored portfolio (empty when nothing is stored yet)."""

    @abstractmethod
    def save(self, portfolio: Portfolio) -> None:
        """Persist the portfolio atomically."""


class JsonPortfolioRepository(PortfolioRepository):
    """File-backed portfolio at ``data/portfolio.json`` by default."""

    def __init__(self, path: str | os.PathLike = "data/portfolio.json"):
        self._path = Path(path)

    @property
    def lock_path(self) -> Path:
        """Lock file guarding the read-modify-write cycle of this portfolio.

        Lives next to the JSON (``portfolio.json.lock``) so every writer —
        API, CLI, Streamlit — shares the same advisory lock.
        """
        return Path(str(self._path) + ".lock")

    def load(self) -> Portfolio:
        if not self._path.exists():
            return Portfolio()
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                return Portfolio.from_dict(json.load(handle))
        except (json.JSONDecodeError, KeyError, ValueError):
            self._quarantine(self._path)
            return Portfolio()

    def save(self, portfolio: Portfolio) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{self._path.name}.", suffix=".tmp", dir=self._path.parent
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(portfolio.to_dict(), handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, self._path)
        os.chmod(self._path, 0o600)

    def _quarantine(self, path: Path) -> None:
        """Rename a corrupt JSON file so the previous baseline is preserved."""
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        corrupted = path.with_name(f"{path.name}.corrupt-{stamp}")
        try:
            os.replace(path, corrupted)
        except OSError:
            pass
