"""전역 설정 및 거래처별 설정 로드/저장 모듈."""
from __future__ import annotations

import json
from pathlib import Path

_BASE = Path(__file__).parent.parent  # 프로젝트 루트

_GLOBAL_DEFAULTS = {
    "watch_folder": str(_BASE / "PDF-OUT"),
    "source_root": str(_BASE),
    "reports_folder": str(_BASE / "reports"),
    "poll_interval": 5,
    "global_mode": "quick",
    "poppler_path": (
        r"C:\Users\tnegA\AppData\Local\Microsoft\WinGet\Packages"
        r"\oschwartz10612.Poppler_Microsoft.Winget.Source_8wekyb3d8bbwe"
        r"\poppler-25.07.0\Library\bin"
    ),
}

_CLIENT_DEFAULTS = {
    "default_mode": None,        # None → 전역 설정 사용
    "ai_type": "auto",           # "guide" | "artboard" | "auto"
    "cover_type": "single",      # "single" | "spread"
    "source_folder": None,       # None → 거래처명과 동일
}


def load_global(config_path: str | Path | None = None) -> dict:
    """config.json 로드. 파일 없으면 기본값 반환."""
    path = Path(config_path) if config_path else _BASE / "config.json"
    cfg = dict(_GLOBAL_DEFAULTS)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


def save_global(cfg: dict, config_path: str | Path | None = None) -> None:
    path = Path(config_path) if config_path else _BASE / "config.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def load_client(client_name: str, clients_dir: str | Path | None = None) -> dict:
    """거래처 설정 로드. 파일 없으면 기본값 반환."""
    cdir = Path(clients_dir) if clients_dir else _BASE / "clients"
    path = cdir / f"{client_name}.json"
    cfg = dict(_CLIENT_DEFAULTS)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    if cfg["source_folder"] is None:
        cfg["source_folder"] = client_name
    return cfg


def save_client(client_name: str, cfg: dict,
                clients_dir: str | Path | None = None) -> None:
    cdir = Path(clients_dir) if clients_dir else _BASE / "clients"
    cdir.mkdir(parents=True, exist_ok=True)
    path = cdir / f"{client_name}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
