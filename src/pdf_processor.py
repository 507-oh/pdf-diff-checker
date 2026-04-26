"""PDF 렌더링 및 안내선 기반 크롭 모듈 (pymupdf 사용)."""
from __future__ import annotations

import fitz  # pymupdf
from PIL import Image

DPI_QUICK = 150
DPI_DEEP = 300


def _dpi_to_matrix(dpi: int) -> fitz.Matrix:
    return fitz.Matrix(dpi / 72, dpi / 72)


def pdf_to_images(pdf_path: str, mode: str = "quick", **_) -> list[Image.Image]:
    """PDF 전 페이지를 PIL Image 리스트로 변환."""
    dpi = DPI_DEEP if mode == "deep" else DPI_QUICK
    mat = _dpi_to_matrix(dpi)
    doc = fitz.open(pdf_path)
    images = []
    for page in doc:
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        images.append(img)
    doc.close()
    return images


def get_page_size_pt(pdf_path: str) -> tuple[float, float]:
    """PDF 첫 페이지 크기를 포인트 단위 (width, height)로 반환."""
    doc = fitz.open(pdf_path)
    rect = doc[0].rect
    doc.close()
    return rect.width, rect.height


def _get_guide_lines(pdf_path: str) -> tuple[list[float], list[float]]:
    """
    pymupdf로 PDF 첫 페이지에서 Acrobat 안내선 좌표 추출.
    반환: (x_coords 수직 안내선, y_coords 수평 안내선) — 포인트 단위
    """
    doc = fitz.open(pdf_path)
    x_set: set[float] = set()
    y_set: set[float] = set()

    try:
        # 페이지 드로잉 오브젝트에서 안내선 선분 탐색
        page = doc[0]
        pw, ph = page.rect.width, page.rect.height

        for item in page.get_drawings():
            rect = item.get("rect") or fitz.Rect()
            # 수직선: width<2, height>80%
            if rect.width < 2 and rect.height > ph * 0.8:
                x_set.add(round((rect.x0 + rect.x1) / 2, 2))
            # 수평선: height<2, width>80%
            if rect.height < 2 and rect.width > pw * 0.8:
                y_set.add(round((rect.y0 + rect.y1) / 2, 2))

        # 방법 2: PDF 원시 스트림에서 /Guide 파싱
        if not x_set and not y_set:
            x_set, y_set = _parse_guides_from_xref(doc)

    except Exception:
        pass

    doc.close()
    return sorted(x_set), sorted(y_set)


def _parse_guides_from_xref(doc: fitz.Document) -> tuple[set[float], set[float]]:
    """PDF xref 스트림에서 Acrobat 안내선 좌표 직접 파싱."""
    x_set: set[float] = set()
    y_set: set[float] = set()
    try:
        for xref in range(1, doc.xref_length()):
            raw = doc.xref_stream_raw(xref)
            if raw and b"Guide" in raw:
                # /H 수평, /V 수직 안내선 파싱
                import re
                for m in re.finditer(rb'/V\s+([\d.]+)', raw):
                    x_set.add(float(m.group(1)))
                for m in re.finditer(rb'/H\s+([\d.]+)', raw):
                    y_set.add(float(m.group(1)))
    except Exception:
        pass
    return x_set, y_set


def get_guide_x_coords(pdf_path: str) -> list[float]:
    """PDF 첫 페이지의 수직 안내선 X 좌표 목록 반환 (포인트 단위)."""
    x_coords, _ = _get_guide_lines(pdf_path)
    return x_coords


def get_guide_y_coords(pdf_path: str) -> list[float]:
    """PDF 첫 페이지의 수평 안내선 Y 좌표 목록 반환 (포인트 단위)."""
    _, y_coords = _get_guide_lines(pdf_path)
    return y_coords


def _render_clip(pdf_path: str, clip: fitz.Rect, dpi: int) -> Image.Image:
    """PDF 첫 페이지의 지정 영역을 렌더링하여 PIL Image 반환."""
    doc = fitz.open(pdf_path)
    mat = _dpi_to_matrix(dpi)
    pix = doc[0].get_pixmap(matrix=mat, clip=clip, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()
    return img


def crop_spread_to_parts(pdf_path: str, x_left_pt: float, x_right_pt: float,
                         mode: str = "quick", **_) -> tuple[Image.Image, Image.Image, Image.Image]:
    """
    펼침면 PDF 첫 페이지를 (뒤표지, 세네카, 앞표지) 3분할.
    x_left_pt, x_right_pt: 세네카 좌우 경계 X 좌표 (포인트 단위)
    """
    doc = fitz.open(pdf_path)
    mb = doc[0].rect
    doc.close()
    dpi = DPI_DEEP if mode == "deep" else DPI_QUICK

    back  = _render_clip(pdf_path, fitz.Rect(mb.x0,    mb.y0, x_left_pt,  mb.y1), dpi)
    spine = _render_clip(pdf_path, fitz.Rect(x_left_pt, mb.y0, x_right_pt, mb.y1), dpi)
    front = _render_clip(pdf_path, fitz.Rect(x_right_pt, mb.y0, mb.x1,    mb.y1), dpi)
    return back, spine, front


def crop_ai_pdf_by_guide_y(pdf_path: str, guide_y_pt: float,
                            mode: str = "quick", **_) -> tuple[Image.Image, Image.Image]:
    """
    .ai에서 내보낸 단일 페이지 PDF를 수평 안내선 guide_y_pt 기준으로 위아래 2분할.
    pymupdf 좌표계: y=0이 페이지 상단.
    """
    doc = fitz.open(pdf_path)
    mb = doc[0].rect
    doc.close()
    dpi = DPI_DEEP if mode == "deep" else DPI_QUICK

    top    = _render_clip(pdf_path, fitz.Rect(mb.x0, mb.y0, mb.x1, guide_y_pt), dpi)
    bottom = _render_clip(pdf_path, fitz.Rect(mb.x0, guide_y_pt, mb.x1, mb.y1), dpi)
    return top, bottom
