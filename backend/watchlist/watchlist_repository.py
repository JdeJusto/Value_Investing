"""Watchlist persistence: load and save a Watchlist from a JSON file."""

import json
import os
import tempfile
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path

from backend.watchlist.models import Watchlist


class WatchlistRepository(ABC):
    @abstractmethod
    def load(self) -> Watchlist:
        """The stored watchlist (empty when nothing is stored yet)."""

    @abstractmethod
    def save(self, watchlist: Watchlist) -> None:
        """Persist the watchlist atomically."""


class JsonWatchlistRepository(WatchlistRepository):
    """File-backed watchlist at ``data/watchlist.json`` by default."""

    def __init__(self, path: str | Path = "data/watchlist.json"):
        self._path = Path(path)

    def load(self) -> Watchlist:
        if not self._path.exists():
            return Watchlist()
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                return Watchlist.from_dict(json.load(handle))
        except (json.JSONDecodeError, KeyError, ValueError):
            self._quarantine(self._path)
            return Watchlist()

    def save(self, watchlist: Watchlist) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{self._path.name}.", suffix=".tmp", dir=self._path.parent
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(watchlist.to_dict(), handle, indent=2)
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
