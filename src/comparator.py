"""픽셀 비교 엔진 — 두 PIL Image에서 차이 영역(원)을 추출."""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

# Quick/Deep 모드별 임계값 (0~255)
_THRESHOLD = {"quick": 30, "deep": 15}
# 최소 차이 면적 (픽셀²) — 노이즈 제거
_MIN_AREA = {"quick": 200, "deep": 50}


def _to_cv2(img: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


def compare_images(orig: Image.Image, out: Image.Image,
                   mode: str = "quick") -> list[dict]:
    """
    두 이미지를 비교하여 차이 원 목록 반환.
    반환: [{"cx": int, "cy": int, "r": int, "area": int}, ...]
    좌표는 out 이미지 픽셀 단위.
    """
    a = _to_cv2(orig)
    b = _to_cv2(out)

    # 크기 정규화 (out 기준)
    if a.shape != b.shape:
        a = cv2.resize(a, (b.shape[1], b.shape[0]), interpolation=cv2.INTER_AREA)

    diff = cv2.absdiff(a, b)
    gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(gray, _THRESHOLD[mode], 255, cv2.THRESH_BINARY)

    # 모폴로지 팽창으로 인접 픽셀 연결
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    dilated = cv2.dilate(mask, kernel, iterations=2)

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    results = []
    min_area = _MIN_AREA[mode]
    for cnt in contours:
        area = int(cv2.contourArea(cnt))
        if area < min_area:
            continue
        (cx, cy), radius = cv2.minEnclosingCircle(cnt)
        results.append({
            "cx": int(cx),
            "cy": int(cy),
            "r": max(int(radius) + 10, 20),  # 최소 반지름 20px, 여백 10px
            "area": area,
        })
    return results


def compare_pages(orig_images: list[Image.Image],
                  out_images: list[Image.Image],
                  mode: str = "quick") -> list[dict]:
    """
    페이지별 비교 결과 반환.
    반환: [{"page": 1, "status": "NG"|"OK", "diffs": [...], "orig": Image, "out": Image}, ...]
    """
    results = []
    for i, (orig, out) in enumerate(zip(orig_images, out_images), start=1):
        diffs = compare_images(orig, out, mode=mode)
        results.append({
            "page": i,
            "status": "NG" if diffs else "OK",
            "diffs": diffs,
            "orig": orig,
            "out": out,
        })
    # 원본 페이지 수가 더 많으면 "누락 페이지"로 NG 처리
    for i in range(len(out_images) + 1, len(orig_images) + 1):
        results.append({
            "page": i,
            "status": "NG",
            "diffs": [{"cx": 0, "cy": 0, "r": 0, "area": 0, "note": "페이지 누락"}],
            "orig": orig_images[i - 1],
            "out": None,
        })
    return results
