"""CLI 진입점: python src/main.py --orig 원본.pdf --out 출력.pdf [--mode quick|deep]"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

# src 패키지 내부 import를 위해 경로 추가
sys.path.insert(0, str(Path(__file__).parent))

from comparator import compare_pages
from pdf_processor import pdf_to_images
from reporter import generate_report


def run(orig_path: str, out_path: str, mode: str,
        reports_dir: str = "reports") -> Path:
    print(f"[비교 시작] 모드={mode.upper()}")
    print(f"  원본: {orig_path}")
    print(f"  출력: {out_path}")

    print("  원본 PDF 렌더링 중...")
    orig_images = pdf_to_images(orig_path, mode=mode)
    print(f"  원본 {len(orig_images)}페이지 완료")

    print("  출력 PDF 렌더링 중...")
    out_images = pdf_to_images(out_path, mode=mode)
    print(f"  출력 {len(out_images)}페이지 완료")

    print("  픽셀 비교 중...")
    results = compare_pages(orig_images, out_images, mode=mode)

    ng_count = sum(1 for r in results if r["status"] == "NG")
    print(f"  비교 완료 - NG {ng_count}/{len(results)} 페이지")

    orig_stem = Path(orig_path).stem
    out_stem = Path(out_path).stem
    client = out_stem.split("-")[0] if "-" in out_stem else out_stem
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder_name = f"{out_stem}-{ts}"
    output_dir = Path(reports_dir) / folder_name

    print(f"  리포트 생성 중: {output_dir}")
    report = generate_report(
        page_results=results,
        client=client,
        filename=orig_stem,
        mode=mode,
        output_dir=output_dir,
        open_browser=True,
    )
    print(f"[완료] {report}")
    return report


def main():
    parser = argparse.ArgumentParser(description="CTP PDF 비교 도구")
    parser.add_argument("--orig", required=True, help="원본 PDF 경로")
    parser.add_argument("--out",  required=True, help="출력용 PDF 경로")
    parser.add_argument("--mode", default="quick", choices=["quick", "deep"],
                        help="비교 모드 (기본: quick)")
    parser.add_argument("--reports", default="reports", help="리포트 저장 폴더")
    args = parser.parse_args()

    if not Path(args.orig).exists():
        print(f"오류: 원본 파일 없음 → {args.orig}", file=sys.stderr)
        sys.exit(1)
    if not Path(args.out).exists():
        print(f"오류: 출력 파일 없음 → {args.out}", file=sys.stderr)
        sys.exit(1)

    run(args.orig, args.out, args.mode, args.reports)


if __name__ == "__main__":
    main()
