"""출력 PDF 파일명에서 거래처명·파일명을 파싱하고 원본 파일을 탐색."""
from __future__ import annotations

from pathlib import Path


def parse_output_filename(filename: str) -> tuple[str, str]:
    """
    '거래처명-파일명.pdf' → (거래처명, 파일명_without_ext)
    하이픈이 여러 개면 첫 번째 하이픈으로 분리.
    예: '삼성-브로슈어-2026.pdf' → ('삼성', '브로슈어-2026')
    """
    stem = Path(filename).stem
    idx = stem.find("-")
    if idx == -1:
        return stem, stem
    return stem[:idx], stem[idx + 1:]


def find_source_file(client_name: str, file_stem: str,
                     source_root: str) -> Path | None:
    """
    source_root/client_folder/ 하위에서 file_stem.ai 또는 file_stem.pdf 탐색.
    탐색 순서: .ai → .pdf
    file_stem에 확장자 변형(공백→_,  대소문자)도 시도.
    """
    root = Path(source_root)
    # 거래처 폴더 후보: 정확히 일치 → 대소문자 무시 → 부분 일치
    candidates = _find_client_folder(root, client_name)

    for folder in candidates:
        for ext in (".ai", ".pdf"):
            # 정확한 이름
            p = folder / (file_stem + ext)
            if p.exists():
                return p
            # 대소문자 무시 검색
            found = _icase_find(folder, file_stem + ext)
            if found:
                return found
    return None


def _find_client_folder(root: Path, client_name: str) -> list[Path]:
    if not root.exists():
        return []
    exact = root / client_name
    if exact.is_dir():
        return [exact]
    # 대소문자 무시
    matches = [d for d in root.iterdir()
               if d.is_dir() and d.name.lower() == client_name.lower()]
    if matches:
        return matches
    # 부분 일치 (폴더명이 거래처명을 포함)
    partials = [d for d in root.iterdir()
                if d.is_dir() and client_name.lower() in d.name.lower()]
    return partials


def _icase_find(folder: Path, filename: str) -> Path | None:
    """폴더 내에서 대소문자 무시로 파일 탐색."""
    if not folder.exists():
        return None
    target = filename.lower()
    for f in folder.iterdir():
        if f.name.lower() == target:
            return f
    return None


def resolve_match(out_pdf_path: str, source_root: str,
                  clients_dir: str | None = None) -> dict | None:
    """
    출력 PDF 경로로부터 원본 파일 경로와 거래처 설정을 반환.
    반환: {"client": str, "file_stem": str, "source": Path, "out": Path}
    원본 없으면 None.
    """
    out_path = Path(out_pdf_path)
    client, file_stem = parse_output_filename(out_path.name)

    source = find_source_file(client, file_stem, source_root)
    if source is None:
        return None

    return {
        "client": client,
        "file_stem": file_stem,
        "source": source,
        "out": out_path,
    }
