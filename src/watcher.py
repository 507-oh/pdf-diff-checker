"""PDF-OUT 폴더 감시 모듈 (네트워크 드라이브 대응 — PollingObserver 사용)."""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from watchdog.events import FileSystemEventHandler
from watchdog.observers.polling import PollingObserver

import config as cfg_mod
import matcher as mtc
from comparator import compare_pages
from pdf_processor import pdf_to_images
from reporter import generate_report


class _PDFHandler(FileSystemEventHandler):
    def __init__(self, global_cfg: dict):
        self._cfg = global_cfg
        self._pending: dict[str, float] = {}  # path → last_size_check_time

    def on_created(self, event):
        if event.is_directory:
            return
        path = event.src_path
        if path.lower().endswith(".pdf"):
            self._pending[path] = 0.0
            print(f"[감지] 새 파일: {Path(path).name}")

    def on_modified(self, event):
        if not event.is_directory and event.src_path.lower().endswith(".pdf"):
            self._pending[event.src_path] = 0.0

    def poll_pending(self):
        """파일 크기가 2회 연속 안정되면 비교 실행. 주기적으로 호출."""
        done = []
        for path, prev_size in list(self._pending.items()):
            try:
                cur_size = os.path.getsize(path)
            except OSError:
                continue
            if cur_size == prev_size and cur_size > 0:
                done.append(path)
            else:
                self._pending[path] = cur_size
        for path in done:
            del self._pending[path]
            self._process(path)

    def _process(self, out_pdf: str):
        source_root = self._cfg["source_root"]
        reports_dir = self._cfg["reports_folder"]
        global_mode = self._cfg.get("global_mode", "quick")

        match = mtc.resolve_match(out_pdf, source_root)
        if match is None:
            print(f"[경고] 원본 파일 없음: {Path(out_pdf).name}")
            return

        client = match["client"]
        client_cfg = cfg_mod.load_client(client)
        mode = client_cfg.get("default_mode") or global_mode
        source_path = str(match["source"])
        file_stem = match["file_stem"]

        cover_type = client_cfg.get("cover_type", "single")
        ai_type = client_cfg.get("ai_type", "auto")
        poppler = self._cfg.get("poppler_path")

        print(f"[비교 시작] {client} / {file_stem} ({mode.upper()})")
        try:
            orig_images = self._load_orig_images(
                source_path, ai_type, cover_type, out_pdf, mode, poppler)
            out_images = pdf_to_images(out_pdf, mode=mode, poppler=poppler)
            results = compare_pages(orig_images, out_images, mode=mode)
            ng = sum(1 for r in results if r["status"] == "NG")

            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_stem = Path(out_pdf).stem
            output_dir = Path(reports_dir) / f"{out_stem}-{ts}"
            report = generate_report(results, client, file_stem, mode,
                                     output_dir, open_browser=True)
            print(f"[완료] NG {ng}/{len(results)}p  {report}")
        except Exception as e:
            print(f"[오류] {e}")

    def _load_orig_images(self, source_path: str, ai_type: str,
                          cover_type: str, out_pdf: str,
                          mode: str, poppler: str | None) -> list:
        """원본 파일 타입에 따라 이미지 리스트 반환."""
        ext = Path(source_path).suffix.lower()

        if ext == ".ai":
            # .ai → Illustrator COM으로 PDF 변환 후 렌더링
            from ai_processor import convert_ai_to_pdfs
            tmp_pdfs = convert_ai_to_pdfs(source_path, ai_type=ai_type)
            images = []
            for p in tmp_pdfs:
                images.extend(pdf_to_images(p, mode=mode, poppler=poppler))
            return images

        if cover_type == "spread":
            # 펼침면 PDF → 안내선으로 3분할 → 원본 낱장 PDF와 비교
            from pdf_processor import get_guide_x_coords, crop_spread_to_parts
            x_coords = get_guide_x_coords(out_pdf)
            if len(x_coords) >= 2:
                back, spine, front = crop_spread_to_parts(
                    out_pdf, x_coords[0], x_coords[-1], mode=mode, poppler=poppler)
                return [back, spine, front]
            # 안내선 없으면 일반 렌더링
            print("[경고] 펼침면 안내선 없음 - 일반 비교로 전환")

        return pdf_to_images(source_path, mode=mode, poppler=poppler)


def start(config_path: str | None = None):
    """감시 루프 시작 (Ctrl+C로 종료)."""
    global_cfg = cfg_mod.load_global(config_path)
    watch_folder = global_cfg["watch_folder"]
    interval = int(global_cfg.get("poll_interval", 5))

    Path(watch_folder).mkdir(parents=True, exist_ok=True)
    Path(global_cfg["reports_folder"]).mkdir(parents=True, exist_ok=True)

    handler = _PDFHandler(global_cfg)
    observer = PollingObserver(timeout=interval)
    observer.schedule(handler, watch_folder, recursive=False)
    observer.start()

    print(f"[감시 시작] {watch_folder}  (폴링 {interval}초)")
    print("  Ctrl+C 로 종료")
    try:
        while True:
            time.sleep(interval)
            handler.poll_pending()
    except KeyboardInterrupt:
        pass
    finally:
        observer.stop()
        observer.join()
        print("[감시 종료]")


if __name__ == "__main__":
    start()
