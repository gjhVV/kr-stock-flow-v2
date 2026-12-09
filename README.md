
# 국내 주식 투자자별 순매수 분석 시스템

KOSPI 및 KOSDAQ 일반주식의 투자자별 순매수 데이터를 수집하고 분석하는 시스템입니다.

## 주요 기능

- KOSPI + KOSDAQ 일반주식 전체 수집
- 외국인·기관·개인 순매수 분석
- 종목별 순매수 수량 및 금액
- 거래일별 종가 자동 갱신
- 최근 1개월 주가 차트
- GitHub Actions 자동 실행
- PC 및 모바일 HTS 화면 제공

## 기술 구성

- Python
- Naver 증권 데이터 API
- GitHub Actions
- JSON 데이터 저장
- HTML / CSS / JavaScript

## 데이터 수집 원칙

- 한국 거래일 기준 처리
- 장 마감 이후 종가 갱신
- 데이터 오류 시 기존 정상 데이터 보존
- 수집 실패 및 누락 기록
- 종목 코드 기준 데이터 통합

## 프로젝트 구조

```text
kr-stock-flow-v2/
├── .github/
│   └── workflows/
├── data/
├── src/
├── index.html
├── requirements.txt
└── README.md
```
