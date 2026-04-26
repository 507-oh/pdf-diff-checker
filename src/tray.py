"""
시스템 트레이 아이콘 — pystray 기반.
트레이에서 모드 전환, 감시 시작/중지, 최근 리포트 열기, 자동 시작 등록/해제, 종료.
"""
from __future__ import annotations

import sys
import threading
import webbrowser
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))

import config as cfg_mod

_BASE = Path(__file__).parent.parent
_WATCHER_THREAD: threading.Thread | None = None
_WATCHER_STOP = threading.Event()
_ICON_SIZE = 64
_APP_NAME = "CTP PDF Diff"
_REG_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"


def _make_icon(color: str = "#e94560") -> Image.Image:
    """트레이 아이콘 이미지 생성 (간단한 원형 아이콘)."""
    img = Image.new("RGBA", (_ICON_SIZE, _ICON_SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    margin = 6
    draw.ellipse(
        [margin, margin, _ICON_SIZE - margin, _ICON_SIZE - margin],
        fill=color, outline="#ffffff", width=3
    )
    draw.text((_ICON_SIZE // 2 - 8, _ICON_SIZE // 2 - 8), "PDF", fill="#ffffff")
    return img


def _get_latest_report() -> Path | None:
    cfg = cfg_mod.load_global()
    latest = Path(cfg["reports_folder"]) / "latest.html"
    return latest if latest.exists() else None


def _toggle_mode(icon: pystray.Icon, cfg_path: Path | None = None):
    cfg = cfg_mod.load_global(cfg_path)
    new_mode = "deep" if cfg.get("global_mode") == "quick" else "quick"
    cfg["global_mode"] = new_mode
    cfg_mod.save_global(cfg, cfg_path)
    icon.icon = _make_icon("#53d8fb" if new_mode == "deep" else "#e94560")
    _rebuild_menu(icon, cfg_path)
    print(f"[모드 변경] {new_mode.upper()}")


def _start_watcher(cfg_path: Path | None = None):
    global _WATCHER_THREAD, _WATCHER_STOP
    if _WATCHER_THREAD and _WATCHER_THREAD.is_alive():
        print("[알림] 이미 감시 중")
        return
    _WATCHER_STOP.clear()

    def _run():
        import watcher as w
        w.start(cfg_path)

    _WATCHER_THREAD = threading.Thread(target=_run, daemon=True)
    _WATCHER_THREAD.start()
    print("[감시 시작]")


def _stop_watcher():
    _WATCHER_STOP.set()
    print("[감시 중지]")


def _open_latest():
    report = _get_latest_report()
    if report:
        webbrowser.open(report.resolve().as_uri())
    else:
        print("[알림] 최근 리포트 없음")


def _set_autostart(enable: bool):
    """Windows 레지스트리에 자동 시작 등록/해제."""
    import winreg
    exe = sys.executable
    script = str(Path(__file__).resolve())
    value = f'"{exe}" "{script}"'
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEY, 0,
                             winreg.KEY_SET_VALUE)
        if enable:
            winreg.SetValueEx(key, _APP_NAME, 0, winreg.REG_SZ, value)
            print("[자동 시작] 등록 완료")
        else:
            try:
                winreg.DeleteValue(key, _APP_NAME)
                print("[자동 시작] 해제 완료")
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
    except Exception as e:
        print(f"[자동 시작 오류] {e}")


def _is_autostart() -> bool:
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEY)
        winreg.QueryValueEx(key, _APP_NAME)
        winreg.CloseKey(key)
        return True
    except Exception:
        return False


def _rebuild_menu(icon: pystray.Icon, cfg_path: Path | None = None):
    cfg = cfg_mod.load_global(cfg_path)
    mode = cfg.get("global_mode", "quick")
    autostart = _is_autostart()
    watching = _WATCHER_THREAD is not None and _WATCHER_THREAD.is_alive()

    icon.menu = pystray.Menu(
        pystray.MenuItem(
            f"모드: {'QUICK' if mode == 'quick' else 'DEEP'} (클릭으로 전환)",
            lambda i, item: _toggle_mode(icon, cfg_path)
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "감시 중지" if watching else "감시 시작",
            lambda i, item: _stop_watcher() if watching else _start_watcher(cfg_path)
        ),
        pystray.MenuItem("최근 리포트 열기", lambda i, item: _open_latest()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "자동 시작 해제" if autostart else "자동 시작 등록",
            lambda i, item: _set_autostart(not autostart)
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("종료", lambda i, item: i.stop()),
    )


def run(cfg_path: str | None = None, auto_start_watcher: bool = True):
    """트레이 아이콘 실행 (블로킹). auto_start_watcher=True면 감시 자동 시작."""
    _cfg_path = Path(cfg_path) if cfg_path else None
    cfg = cfg_mod.load_global(_cfg_path)
    mode = cfg.get("global_mode", "quick")
    color = "#53d8fb" if mode == "deep" else "#e94560"
    icon_img = _make_icon(color)

    icon = pystray.Icon(_APP_NAME, icon_img, _APP_NAME)
    _rebuild_menu(icon, _cfg_path)

    if auto_start_watcher:
        _start_watcher(_cfg_path)

    icon.run()


if __name__ == "__main__":
    run()
