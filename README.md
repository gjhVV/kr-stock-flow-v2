
# 📈 국내 주식 투자자별 순매수 분석 시스템

KOSPI와 KOSDAQ 일반주식을 대상으로 투자자별 순매수 데이터를 수집하고 분석하는 Streamlit 기반 주식 분석 시스템입니다.

## 1. 주요 기능

- KOSPI 일반주식 데이터 수집
- KOSDAQ 일반주식 데이터 수집
- 외국인 순매수 분석
- 기관 순매수 분석
- 개인 순매수 분석
- 투자자별 순매수 랭킹
- 2개 이상 투자자 동시 순매수 검색
- 3개 투자자 동시 순매수 검색
- 최근 1개월 종가 차트
- 종목명 및 종목코드 검색
- 시장별 종목 필터
- 순매수 금액 및 수량 정렬
- 모바일 및 데스크탑 화면 지원

## 2. 시스템 구성

| 구성 | 기술 |
|---|---|
| 데이터 수집 | Python |
| 증권 데이터 | 네이버 증권 API |
| 종목 목록 | KRX 일반주식 목록 |
| 데이터 저장 | JSON |
| 데이터 검증 | Python |
| 웹 화면 | Streamlit |
| 차트 | Plotly |
| 자동 실행 | GitHub Actions |
| 배포 | Streamlit Community Cloud |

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
├── app.py
├── config.py
├── stock_universe.py
├── naver_client.py
├── collector.py
├── data_validator.py
├── requirements.txt
├── README.md
└── .gitignore
```

## 4. 설치 방법

Python 3.12 이상을 권장합니다.

```bash
pip install -r requirements.txt
```

## 5. 웹 화면 실행

```bash
streamlit run app.py
```

브라우저에서 Streamlit 화면을 확인합니다.

## 6. 데이터 수집

```bash
python collector.py
```

## 7. 데이터 검증

```bash
python data_validator.py
```

## 8. 자동 수집

GitHub Actions를 이용하여 평일 장 마감 후 자동 실행합니다.

기본 예약 시간은 한국 시간 오후 4시 30분입니다.

GitHub Actions 화면에서 수동 실행도 가능합니다.

## 9. 데이터 파일

| 파일 | 설명 |
|---|---|
| data/stock_list.json | 국내 종목 목록 |
| data/ranking.json | 투자자별 순매수 |
| data/price_history.json | 최근 주가 이력 |

## 10. 화면 구성

### 데스크탑
- HTS형 데이터 테이블
- 투자자별 순매수 랭킹
- 종목 검색 및 정렬
- 상세 주가 차트

### 모바일
- 종목별 카드
- 간편 검색
- 시장별 필터
- 투자자별 순매수 확인

## 11. 운영 전 검증 사항

- KRX 일반주식 전체 목록 확보
- 네이버 증권 API 응답 필드 확인
- 투자자별 순매수 금액과 수량 단위 확인
- 주가 데이터 날짜 검증
- 전체 종목 수집 성공률 검증
- GitHub Actions 실행 테스트
- Streamlit 배포 테스트

현재 시스템은 운영 전 검증 단계입니다.

## 12. 투자 유의사항

본 시스템은 공개 시장 데이터를 수집하고 분석하기 위한 도구입니다.

투자 권유 또는 매매 추천 서비스가 아닙니다.
