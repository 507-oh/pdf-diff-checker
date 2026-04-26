# CTP PDF Diff Checker — 구현 플랜

## Context

CTP/필름 출력실 오퍼레이터가 거래처로부터 받은 원본 파일(.ai/.pdf)을 인쇄용 PDF로 변환한 뒤,
원본과 인쇄용 PDF 사이의 차이(텍스트 누락·이동, 이미지 위치 변화·누락, 벡터 선 두께 변화)를
자동으로 감지하고 HTML 리포트로 시각화하는 Windows 데스크톱 도구.

- 회사(Win 10) / 집(Win 11) 양쪽에서 동일하게 동작
- 나중에 Electron UI로 업그레이드 가능하도록 로직/UI 분리 설계
- Python 3.14, Illustrator 2025, Acrobat 2026, PitStop 2023, VS Code, GitHub 사용 환경
- **네트워크 드라이브 구성**: PDF-OUT 폴더와 거래처 원본 폴더가 각각 별도의 네트워크 드라이브에 위치
  - watchdog 기본 이벤트 방식은 네트워크 드라이브에서 불안정 → **폴링 방식** 사용
  - `watchdog.observers.polling.PollingObserver` 사용 (5초 간격 스캔)
  - 원본 탐색 시 네트워크 드라이브 경로를 `config.json`에 절대경로로 설정

---

## 파일 구조 규칙

```
[네트워크 드라이브 A]:/PDF-OUT/          # 출력용 PDF 저장 (감시 대상)
    └─ 거래처명-파일명.pdf

[네트워크 드라이브 B]:/거래처명/          # 원본 파일 (거래처별 폴더)
    └─ 파일명.ai  또는  파일명.pdf

로컬 또는 공용 폴더/
├─ clients/                          # 거래처별 설정
│   └─ 거래처명.json
├─ reports/                          # 비교 결과 보관
│   └─ 거래처명-파일명-YYYYMMDD/
│       ├─ report.html
│       ├─ diff_p01.png
│       ├─ orig_p01.png
│       └─ out_p01.png
└─ src/                              # 소스 코드
    ├─ watcher.py                    # 폴더 감시
    ├─ matcher.py                    # 파일명 파싱 & 원본 매칭
    ├─ ai_processor.py               # .ai → PDF 변환 (Illustrator COM)
    ├─ pdf_processor.py              # PDF 렌더링 & 가이드 크롭
    ├─ comparator.py                 # 픽셀 비교 엔진
    ├─ reporter.py                   # HTML 리포트 생성
    ├─ tray.py                       # 시스템 트레이 아이콘
    ├─ config.py                     # 설정 로드/저장
    └─ templates/
        └─ report.html.j2            # Jinja2 HTML 템플릿
```

---

## 전역 설정 파일 (`config.json`)

```json
{
  "watch_folder": "Z:\\PDF-OUT",          // 출력용 PDF 감시 폴더 (네트워크 드라이브)
  "source_root": "Y:\\",                  // 거래처 원본 폴더 루트 (네트워크 드라이브)
  "reports_folder": "C:\\CTP\\reports",   // 리포트 저장 로컬 경로
  "poll_interval": 5,                     // 폴링 간격 (초)
  "global_mode": "quick"                  // 전역 기본 모드
}
```

---

## 거래처 설정 파일 스키마 (`clients/거래처명.json`)

```json
{
  "name": "거래처명",
  "default_mode": "quick",     // "quick" | "deep"
  "ai_type": "auto",           // "guide" | "artboard" | "auto"
  "cover_type": "single",      // "single" | "spread"
  "source_folder": "거래처명"  // 원본 폴더명 (기본: name과 동일)
}
```

---

## 핵심 모듈 설계

### watcher.py
- `watchdog.observers.polling.PollingObserver`로 `PDF-OUT/` 폴더 감시 (네트워크 드라이브 대응)
- 폴링 간격: 5초 (설정 파일에서 조정 가능)
- 새 `.pdf` 파일 감지 → 파일 크기 안정화 확인(2회 연속 동일 크기) 후 → `matcher.py` 호출
- `config.json`에 PDF-OUT 경로와 거래처 원본 루트 경로를 절대경로로 지정

### matcher.py
- 파일명 파싱: `거래처명-파일명.pdf` → `(거래처명, 파일명)`
- 원본 탐색 순서: `거래처명/파일명.ai` → `거래처명/파일명.pdf` → 없으면 경고
- 거래처 설정 로드 (`clients/거래처명.json`, 없으면 기본값 사용)

### ai_processor.py
- `win32com.client`로 Illustrator 2025 COM 자동화
- `ai_type == "artboard"`: 아트보드 2개 → 각각 PDF 내보내기
- `ai_type == "guide"`: ExtendScript로 수평 안내선 좌표 읽기 → 중앙 기준 크롭 → PDF 2장
- `ai_type == "auto"`: 아트보드 수 확인 → 2개면 artboard, 1개면 guide 처리
- 결과: 임시 PDF 2장 (`tmp/거래처명-파일명_p1.pdf`, `_p2.pdf`)

### pdf_processor.py
- `pymupdf`(fitz)로 PDF 렌더링
  - Quick 모드: 150 DPI
  - Deep 모드: 300 DPI
- 표지 펼침면 크롭:
  - `fitz.Page`에서 수직 안내선(Guide) 좌표 2개 추출
  - 뒤표지 / 세네카 / 앞표지 순으로 3장 크롭
  - 원본 낱장 PDF와 1:1 대응
- 결과: PIL Image 리스트

### comparator.py
- `Pillow` + `OpenCV`로 픽셀 비교
- 두 이미지 크기 정규화 (원본 기준 리사이즈)
- `cv2.absdiff` → 임계값 적용 → 차이 마스크 생성
- 연결된 차이 영역(contour) 추출 → 중심 좌표 + 반지름 계산
- Quick: 임계값 높게(큰 차이만), Deep: 임계값 낮게(미세 차이까지)
- 반환: `[{"page": 1, "cx": 320, "cy": 480, "r": 40, "area": 1200}, ...]`

### reporter.py
- Jinja2 템플릿으로 HTML 생성
- 이미지(orig/out/diff)를 Base64 인코딩하여 HTML에 임베드 (단일 파일 자급자족)
- 또는 `reports/거래처명-파일명-YYYYMMDD/` 폴더에 이미지 저장 후 상대경로 참조 (보관용)
- `reports/latest.html` 심볼릭 링크로 최신 리포트 바로 접근
- 완료 후 브라우저 자동 오픈 (`webbrowser.open`)

### tray.py
- `pystray` + `Pillow`로 시스템 트레이 아이콘
- 우클릭 메뉴:
  - 전역 모드: Quick / Deep 전환 (현재 모드 체크 표시)
  - 감시 시작 / 중지
  - 최근 리포트 열기
  - 종료
- Windows 시작 시 자동 실행: `winreg`로 레지스트리 등록/해제 옵션

---

## HTML 리포트 UI 동작

### 레이아웃
- 좌측: 페이지 썸네일 네비게이션 (NG 페이지 빨간 테두리)
- 우측 메인: 출력용 PDF 이미지 + 차이 원 오버레이 (SVG 레이어)
- 상단 툴바:
  - "원본 보기" 토글 버튼 (출력용 ↔ 원본 전환)
  - Quick/Deep 모드 표시
  - 전체 NG 수 / OK·NG 페이지 수 요약

### 빨간 원 동작 (핵심 요구사항)
- SVG `<circle>` 요소를 이미지 위에 오버레이
- 화면 줌 레벨과 **반비례**하여 원 크기 유지:
  - `r_screen = r_original / zoom_level` (픽셀 단위 고정 크기처럼 보임)
  - 화면을 확대해도 원은 항상 동일한 화면 크기 유지 → 항상 눈에 띔
- CSS `transform-origin` + JavaScript `wheel` 이벤트로 줌 구현

### 손 도구 (패닝)
- 기본 커서: 손 모양(`cursor: grab`)
- 마우스 드래그: `mousedown` → `mousemove` → `mouseup` 이벤트로 `transform: translate()` 적용
- 드래그 중: `cursor: grabbing`

---

## 구현 단계

### Phase 1 — 핵심 비교 엔진 (우선순위 최고)
1. `comparator.py`: 두 PDF를 이미지로 변환 후 픽셀 비교, 차이 좌표 추출
2. `pdf_processor.py`: pymupdf로 PDF → PIL Image (DPI 설정 포함)
3. `reporter.py` + `templates/report.html.j2`: 기본 HTML 리포트 생성
4. CLI 테스트: `python src/main.py --orig 원본.pdf --out 출력.pdf`

### Phase 2 — 파일 감시 & 자동 매칭
5. `watcher.py`: watchdog으로 PDF-OUT 폴더 감시
6. `matcher.py`: 파일명 파싱 & 원본 탐색
7. `config.py`: 거래처 JSON 설정 로드

### Phase 3 — .ai 자동 처리
8. `ai_processor.py`: Illustrator COM 자동화 (artboard / guide / auto 모드)
9. 안내선 좌표 읽기 ExtendScript 작성

### Phase 4 — 표지 펼침면 크롭
10. `pdf_processor.py` 확장: PDF 내 안내선 좌표 추출 → 3분할 크롭

### Phase 5 — 시스템 트레이 & 패키징
11. `tray.py`: pystray 트레이 아이콘
12. Windows 자동 시작 등록
13. `PyInstaller`로 단일 `.exe` 패키징 (회사/집 양쪽 배포용)

---

## 의존성 패키지

```
pymupdf          # PDF 렌더링 & 가이드 좌표 추출
Pillow           # 이미지 처리
opencv-python    # 픽셀 비교 엔진
watchdog         # 폴더 감시
pystray          # 시스템 트레이
pywin32          # Illustrator COM 자동화 (win32com)
Jinja2           # HTML 템플릿
pyinstaller      # 배포용 exe 패키징
```

---

## 검증 방법

1. **Phase 1 검증**: 고의로 다른 두 PDF(텍스트 하나 지운 것)를 만들어 CLI로 비교 실행 → HTML 리포트에서 해당 위치에 빨간 원 표시 확인
2. **Phase 2 검증**: PDF-OUT 폴더에 `테스트거래처-샘플.pdf` 복사 → 자동으로 원본 찾아 비교 실행 확인
3. **Phase 3 검증**: 안내선이 있는 .ai 파일로 자동 크롭 → 2페이지 PDF 생성 확인
4. **Phase 4 검증**: 펼침면 PDF에서 안내선 기준 3분할 크롭 → 원본 낱장과 비교 확인
5. **전체 통합 검증**: 실제 업무 파일로 전체 파이프라인 실행, 300 DPI Deep 모드 리포트 보관 확인

---

## 향후 Electron 업그레이드 경로

- `src/` 내 모든 Python 모듈은 UI와 완전 분리 (순수 로직)
- Phase 5 이후: FastAPI 레이어 추가 → Python 엔진을 REST API로 노출
- Electron이 FastAPI를 백그라운드 프로세스로 실행 + 브라우저 창으로 UI 표시
- HTML 리포트 템플릿은 Electron UI에서 그대로 재사용 가능
