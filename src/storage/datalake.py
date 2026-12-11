"""Data Lake mentah berbasis JSONL berpartisi (source/tanggal)."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Iterable, List, Set

from src.ingestion.base import NewsEvent


class RawDataLake:
    """Menyimpan event mentah hasil akuisisi dalam format JSONL terpartisi."""

    def __init__(self, root_dir: Path):
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self._index_path = self.root_dir / "_seen_ids.txt"
        self._seen_ids: Set[str] = self._load_seen_ids()

    def _load_seen_ids(self) -> Set[str]:
        if not self._index_path.exists():
            return set()
        return {
            line.strip()
            for line in self._index_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }

    def write_events(self, events: Iterable[NewsEvent]) -> List[NewsEvent]:
        """Simpan event baru ke partisi JSONL dan kembalikan hanya event yang belum pernah masuk."""
        now_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        new_events: List[NewsEvent] = []
        new_ids: List[str] = []

        for event in events:
            if event.event_id in self._seen_ids:
                continue
            partition_dir = self.root_dir / f"source={event.source}" / f"date={now_date}"
            partition_dir.mkdir(parents=True, exist_ok=True)
            target_file = partition_dir / "events.jsonl"
            with target_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")

            self._seen_ids.add(event.event_id)
            new_ids.append(event.event_id)
            new_events.append(event)

        if new_ids:
            with self._index_path.open("a", encoding="utf-8") as fh:
                for eid in new_ids:
                    fh.write(eid + "\n")

        return new_events
