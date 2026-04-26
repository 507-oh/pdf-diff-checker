"""PDF 렌더링 및 안내선 기반 크롭 모듈 (pdf2image + poppler 사용)."""
from __future__ import annotations

import os
from pathlib import Path

from pdf2image import convert_from_path
from PIL import Image

# winget으로 설치된 poppler 경로 (config.json에서 오버라이드 가능)
_DEFAULT_POPPLER = (
    r"C:\Users\tnegA\AppData\Local\Microsoft\WinGet\Packages"
    r"\oschwartz10612.Poppler_Microsoft.Winget.Source_8wekyb3d8bbwe"
    r"\poppler-25.07.0\Library\bin"
)

DPI_QUICK = 150
DPI_DEEP = 300


def _poppler_path(override: str | None = None) -> str | None:
    """환경변수 POPPLER_PATH → override → 기본 경로 순으로 반환."""
    path = os.environ.get("POPPLER_PATH") or override or _DEFAULT_POPPLER
    return path if Path(path).exists() else None


def pdf_to_images(pdf_path: str, mode: str = "quick",
                  poppler: str | None = None) -> list[Image.Image]:
    """PDF 전 페이지를 PIL Image 리스트로 변환."""
    dpi = DPI_DEEP if mode == "deep" else DPI_QUICK
    return convert_from_path(pdf_path, dpi=dpi, poppler_path=_poppler_path(poppler))


def get_page_size_pt(pdf_path: str) -> tuple[float, float]:
    """PDF 첫 페이지 크기를 포인트 단위 (width, height)로 반환."""
    import pdfplumber
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        return float(page.width), float(page.height)


def get_guide_x_coords(pdf_path: str) -> list[float]:
    """
    PDF 첫 페이지의 수직 안내선 X 좌표 목록 반환 (포인트 단위).
    Acrobat이 저장한 안내선은 PDF 카탈로그의 /AGGuides 또는 선 오브젝트로 저장됨.
    pdfplumber의 rect/line 오브젝트에서 페이지 전체 높이에 걸친 수직선을 탐색.
    """
    import pdfplumber
    x_coords: set[float] = set()
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        ph = float(page.height)
        # 페이지 외곽을 가로지르는 수직선(x0≈x1, height≈page height)
        for line in page.lines:
            x0, y0, x1, y1 = line["x0"], line["y0"], line["x1"], line["y1"]
            if abs(x1 - x0) < 1.0 and abs(y1 - y0) > ph * 0.8:
                x_coords.add(round((x0 + x1) / 2, 2))
        for rect in page.rects:
            w = rect["x1"] - rect["x0"]
            h = rect["y1"] - rect["y0"]
            if w < 1.0 and h > ph * 0.8:
                x_coords.add(round((rect["x0"] + rect["x1"]) / 2, 2))
    return sorted(x_coords)


def get_guide_y_coords(pdf_path: str) -> list[float]:
    """PDF 첫 페이지의 수평 안내선 Y 좌표 목록 반환 (포인트 단위)."""
    import pdfplumber
    y_coords: set[float] = set()
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        pw = float(page.width)
        for line in page.lines:
            x0, y0, x1, y1 = line["x0"], line["y0"], line["x1"], line["y1"]
            if abs(y1 - y0) < 1.0 and abs(x1 - x0) > pw * 0.8:
                y_coords.add(round((y0 + y1) / 2, 2))
        for rect in page.rects:
            w = rect["x1"] - rect["x0"]
            h = rect["y1"] - rect["y0"]
            if h < 1.0 and w > pw * 0.8:
                y_coords.add(round((rect["y0"] + rect["y1"]) / 2, 2))
    return sorted(y_coords)


def _crop_image_by_ratio(img: Image.Image, x0_ratio: float, x1_ratio: float,
                         y0_ratio: float = 0.0, y1_ratio: float = 1.0) -> Image.Image:
    """이미지를 비율 좌표로 크롭. 비율은 0~1."""
    w, h = img.size
    left = int(w * x0_ratio)
    right = int(w * x1_ratio)
    top = int(h * y0_ratio)
    bottom = int(h * y1_ratio)
    return img.crop((left, top, right, bottom))


def crop_spread_to_parts(pdf_path: str, x_left_pt: float, x_right_pt: float,
                         mode: str = "quick",
                         poppler: str | None = None) -> tuple[Image.Image, Image.Image, Image.Image]:
    """
    펼침면 PDF 첫 페이지를 (뒤표지, 세네카, 앞표지) 3분할.
    x_left_pt, x_right_pt: 세네카 좌우 경계 X 좌표 (포인트 단위)
    """
    pw, _ = get_page_size_pt(pdf_path)
    imgs = pdf_to_images(pdf_path, mode=mode, poppler=poppler)
    img = imgs[0]
    back = _crop_image_by_ratio(img, 0.0, x_left_pt / pw)
    spine = _crop_image_by_ratio(img, x_left_pt / pw, x_right_pt / pw)
    front = _crop_image_by_ratio(img, x_right_pt / pw, 1.0)
    return back, spine, front


def crop_ai_pdf_by_guide_y(pdf_path: str, guide_y_pt: float,
                            mode: str = "quick",
                            poppler: str | None = None) -> tuple[Image.Image, Image.Image]:
    """
    .ai에서 내보낸 단일 페이지 PDF를 수평 안내선 guide_y_pt 기준으로 위아래 2분할.
    pdfplumber 좌표계: y=0이 페이지 상단, y=height가 하단.
    """
    _, ph = get_page_size_pt(pdf_path)
    imgs = pdf_to_images(pdf_path, mode=mode, poppler=poppler)
    img = imgs[0]
    top = _crop_image_by_ratio(img, 0.0, 1.0, 0.0, guide_y_pt / ph)
    bottom = _crop_image_by_ratio(img, 0.0, 1.0, guide_y_pt / ph, 1.0)
    return top, bottom
