"""HTML 리포트 생성 모듈."""
from __future__ import annotations

import base64
import io
import json
import webbrowser
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from PIL import Image

_TEMPLATE_DIR = Path(__file__).parent / "templates"
_THUMB_WIDTH = 96


def _img_to_b64(img: Image.Image, fmt: str = "PNG") -> str:
    buf = io.BytesIO()
    img.save(buf, format=fmt, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def _make_thumb(img: Image.Image) -> Image.Image:
    ratio = _THUMB_WIDTH / img.width
    h = int(img.height * ratio)
    return img.resize((_THUMB_WIDTH, h), Image.LANCZOS)


def generate_report(
    page_results: list[dict],
    client: str,
    filename: str,
    mode: str,
    output_dir: Path,
    open_browser: bool = True,
) -> Path:
    """
    page_results: comparator.compare_pages() 반환값
    output_dir: 리포트 저장 폴더 (없으면 생성)
    반환: 생성된 report.html 경로
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    total_ng = sum(1 for p in page_results if p["status"] == "NG")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    pages_data = []
    for p in page_results:
        orig_img = p.get("orig")
        out_img = p.get("out")

        orig_b64 = _img_to_b64(orig_img) if orig_img else ""
        out_b64 = _img_to_b64(out_img) if out_img else ""
        thumb_src = out_img if out_img else orig_img
        thumb_b64 = _img_to_b64(_make_thumb(thumb_src)) if thumb_src else ""

        pages_data.append({
            "page": p["page"],
            "status": p["status"],
            "diffs": p["diffs"],
            "orig_b64": orig_b64,
            "out_b64": out_b64,
            "thumb_b64": thumb_b64,
        })

    # JSON용 데이터 (이미지 제외)
    pages_json_data = [
        {k: v for k, v in pd.items()}
        for pd in pages_data
    ]
    pages_json = json.dumps(pages_json_data, ensure_ascii=False)

    env = Environment(loader=FileSystemLoader(str(_TEMPLATE_DIR)), autoescape=False)
    tmpl = env.get_template("report.html.j2")
    html = tmpl.render(
        client=client,
        filename=filename,
        mode=mode,
        total_ng=total_ng,
        pages=pages_data,
        pages_json=pages_json,
        timestamp=timestamp,
    )

    report_path = output_dir / "report.html"
    report_path.write_text(html, encoding="utf-8")

    # latest.html 복사 (심볼릭 링크 대신)
    latest = output_dir.parent.resolve() / "latest.html"
    latest.write_text(html, encoding="utf-8")

    if open_browser:
        webbrowser.open(report_path.resolve().as_uri())

    return report_path
