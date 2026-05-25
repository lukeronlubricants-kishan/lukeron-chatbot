import os
import threading
import pandas as pd
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

SIZE_COLS = ["0.5L", "800ml.", "900ml.", "1 LTR", "1.2 LTR", "2.5 LTR",
             "3 LTR", "3.5 LTR", "4.5 LTR", "5 LTR", "7.5 LTR",
             "10 LTR", "15 LTR", "20 LTR", "50 LTR", "210 LTR"]


class PricelistReader:
    def __init__(self, file_path: str):
        self.file_path = file_path
        self._df: pd.DataFrame | None = None
        self._lock = threading.Lock()
        self._load()
        self._start_watcher()

    def _load(self):
        if not os.path.exists(self.file_path):
            return
        try:
            raw = pd.read_excel(self.file_path, engine="openpyxl", header=0)
            # Real headers live in the first data row
            raw.columns = [str(c).strip() for c in raw.iloc[0]]
            df = raw.iloc[1:].reset_index(drop=True)
            df = df.dropna(how="all")
            # Normalise "x" → "N/A" for clarity
            for col in SIZE_COLS:
                if col in df.columns:
                    df[col] = df[col].apply(
                        lambda v: "N/A" if str(v).strip().lower() == "x" else v
                    )
            with self._lock:
                self._df = df
        except Exception as e:
            print(f"Error loading Excel file: {e}")

    def _start_watcher(self):
        handler = _ReloadHandler(self)
        observer = Observer()
        watch_dir = os.path.dirname(os.path.abspath(self.file_path)) or "."
        observer.schedule(handler, path=watch_dir, recursive=False)
        observer.daemon = True
        observer.start()

    # ── public API ────────────────────────────────────────────────────────────

    def get_context(self) -> str:
        with self._lock:
            if self._df is None or self._df.empty:
                return "No pricelist data available."
            return self._df.to_string(index=False)

    def get_summary(self) -> str:
        with self._lock:
            if self._df is None or self._df.empty:
                return "No data loaded."
            rows = len(self._df)
            series = self._df["Series"].dropna().unique().tolist() if "Series" in self._df.columns else []
            return f"{rows} products | Series: {', '.join(series)}"

    def reload(self):
        self._load()


class _ReloadHandler(FileSystemEventHandler):
    def __init__(self, reader: PricelistReader):
        self._reader = reader
        self._filename = os.path.basename(reader.file_path)

    def on_modified(self, event):
        if not event.is_directory and os.path.basename(event.src_path) == self._filename:
            self._reader.reload()

    def on_created(self, event):
        if not event.is_directory and os.path.basename(event.src_path) == self._filename:
            self._reader.reload()
