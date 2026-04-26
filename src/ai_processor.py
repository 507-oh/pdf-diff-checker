"""
Illustrator 2025 COM 자동화로 .ai 파일을 PDF로 변환.

ai_type:
  "artboard"  — 아트보드 2개 이상 → 각 아트보드를 별도 PDF로 내보내기
  "guide"     — 아트보드 1개 + 수평 안내선 → 안내선 기준 2분할 후 PDF
  "auto"      — 아트보드 수 자동 감지 후 artboard/guide 선택
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import win32com.client


_GUIDE_SCRIPT = r"""
// ExtendScript: 첫 번째 수평 안내선 Y 좌표 반환 (포인트 단위)
// 안내선이 없으면 -1 반환
var doc = app.activeDocument;
var guides = doc.guides;
var result = -1;
for (var i = 0; i < guides.length; i++) {
    if (guides[i].orientation == GuidelineOrientation.horizontal) {
        result = guides[i].position;
        break;
    }
}
result;
"""

_EXPORT_ARTBOARD_SCRIPT = r"""
// ExtendScript: 지정 아트보드 번호(0-based)를 PDF로 내보내기
// 전달 인수: outPath, artboardIndex
var outFile = new File('%s');
var opts = new PDFSaveOptions();
opts.pDFPreset = '[PDF/X-4:2008]';
opts.compatibility = PDFCompatibility.ACROBAT5;
opts.generateThumbnails = false;
opts.preserveEditability = false;
app.activeDocument.exportFile(outFile, ExportType.PDFFORMAT, opts);
"""


def _get_illustrator() -> object:
    """Illustrator COM 객체 반환 (이미 열려있으면 재사용)."""
    try:
        return win32com.client.GetActiveObject("Illustrator.Application")
    except Exception:
        return win32com.client.Dispatch("Illustrator.Application")


def _open_document(ai: object, ai_path: str) -> object:
    """Illustrator에서 .ai 파일 열기."""
    abs_path = str(Path(ai_path).resolve())
    doc = ai.Open(abs_path)
    return doc


def _count_artboards(doc: object) -> int:
    try:
        return doc.Artboards.Count
    except Exception:
        return 1


def _run_script(ai: object, script: str) -> str:
    """DoJavaScript로 ExtendScript 실행하고 결과 반환."""
    return str(ai.DoJavaScript(script))


def _export_artboard_pdf(doc: object, ai: object,
                         artboard_index: int, out_path: str) -> None:
    """지정 아트보드를 PDF로 저장."""
    opts = win32com.client.Dispatch("Illustrator.PDFSaveOptions")
    opts.ArtboardRange = str(artboard_index + 1)  # 1-based
    opts.SaveMultipleArtboards = True
    doc.SaveAs(out_path, opts)


def _export_full_pdf(doc: object, out_path: str) -> None:
    """현재 문서 전체를 단일 PDF로 저장 (안내선 기준 크롭 전처리용)."""
    opts = win32com.client.Dispatch("Illustrator.PDFSaveOptions")
    opts.SaveMultipleArtboards = False
    doc.SaveAs(str(Path(out_path).resolve()), opts)


def convert_ai_to_pdfs(ai_path: str, ai_type: str = "auto",
                       tmp_dir: str | None = None) -> list[str]:
    """
    .ai 파일을 페이지별 PDF로 변환.
    반환: PDF 경로 리스트 (artboard 모드: 2개, guide 모드: 2개)
    """
    tmp = Path(tmp_dir) if tmp_dir else Path(tempfile.gettempdir()) / "ctp_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    stem = Path(ai_path).stem

    ai_app = _get_illustrator()
    doc = _open_document(ai_app, ai_path)

    try:
        if ai_type == "auto":
            n = _count_artboards(doc)
            ai_type = "artboard" if n >= 2 else "guide"

        if ai_type == "artboard":
            return _export_by_artboards(doc, ai_app, stem, tmp)
        else:
            return _export_by_guide(doc, ai_app, stem, tmp)
    finally:
        doc.Close(2)  # 2 = aiDoNotSaveChanges


def _export_by_artboards(doc: object, ai: object, stem: str, tmp: Path) -> list[str]:
    """각 아트보드를 별도 PDF로 내보내기."""
    n = _count_artboards(doc)
    out_paths = []
    for i in range(min(n, 4)):  # 최대 4개 아트보드
        out_path = str(tmp / f"{stem}_ab{i+1}.pdf")
        _export_artboard_pdf(doc, ai, i, out_path)
        # Illustrator는 아트보드 범위 저장 시 파일명에 인덱스를 붙이기도 함
        # 실제 생성 파일 탐색
        actual = _find_exported(tmp, stem, i + 1)
        out_paths.append(actual or out_path)
    return out_paths


def _find_exported(tmp: Path, stem: str, idx: int) -> str | None:
    """Illustrator가 자동 생성한 파일명 패턴 탐색."""
    for p in tmp.glob(f"{stem}*.pdf"):
        if str(idx) in p.stem:
            return str(p)
    return None


def _export_by_guide(doc: object, ai: object, stem: str, tmp: Path) -> list[str]:
    """안내선 Y 좌표를 읽어 단일 PDF를 내보내고 2분할 정보를 반환."""
    # 먼저 전체 문서를 하나의 PDF로 내보내기
    full_pdf = str(tmp / f"{stem}_full.pdf")
    _export_full_pdf(doc, full_pdf)

    # 수평 안내선 Y 좌표 추출
    guide_y_raw = _run_script(ai, _GUIDE_SCRIPT)
    try:
        guide_y = float(guide_y_raw)
    except ValueError:
        guide_y = -1.0

    if guide_y <= 0:
        # 안내선 없으면 반으로 단순 분할
        from pdf_processor import get_page_size_pt
        _, ph = get_page_size_pt(full_pdf)
        guide_y = ph / 2

    # pdf_processor로 2분할 후 각각 저장
    from pdf_processor import crop_ai_pdf_by_guide_y
    from PIL import Image

    top_img, bot_img = crop_ai_pdf_by_guide_y(full_pdf, guide_y)

    def _save_as_pdf(img: Image.Image, out_path: str) -> str:
        img.save(out_path, "PDF", resolution=150)
        return out_path

    p1 = _save_as_pdf(top_img, str(tmp / f"{stem}_p1.pdf"))
    p2 = _save_as_pdf(bot_img, str(tmp / f"{stem}_p2.pdf"))
    return [p1, p2]
