
# 국내 주식 투자자별 순매수 랭킹

KOSPI + KOSDAQ 일반주식의 투자자별 순매수 및 종가 데이터를 수집하고 분석하는 시스템입니다.

## 1. 주요 기능

- KOSPI 일반주식 수집
- KOSDAQ 일반주식 수집
- 외국인 순매수 데이터
- 기관 순매수 데이터
- 개인 순매수 데이터
- 최근 1개월 종가 데이터
- 투자자별 순매수 랭킹
- GitHub Actions 자동 실행
- JSON 데이터 저장

## 2. 수집 일정

- 평일 장 마감 후 자동 실행
- 한국 시간 오후 4시 10분
- GitHub Actions 수동 실행 지원

## 3. 프로젝트 구조

```text
kr-stock-flow-v2/
│
├── .github/
│   └── workflows/
│       └── daily-collection.yml
│
├── data/
│   └── .gitkeep
│
├── config.py
├── stock_universe.py
├── naver_client.py
├── collector.py
├── data_validator.py
├── requirements.txt
└── README.md
```

## 4. 설치

```bash
pip install -r requirements.txt
```

## 5. 수동 실행

```bash
python collector.py
```

## 6. 데이터 검증

```bash
python data_validator.py
```

## 7. 데이터 파일

- `data/ranking.json`
- `data/realtime_prices.json`

## 8. 중요 사항

현재 네이버 증권 API의 응답 필드 및 종목 목록 API는 실제 실행 검증이 필요합니다.

전체 종목 수집 성공 여부와 데이터 무결성을 확인한 후 운영 자동화를 활성화합니다.

투자 판단을 위한 참고 데이터이며 투자 권유가 아닙니다.
