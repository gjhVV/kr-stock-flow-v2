
# 📈 국내 주식 투자자별 순매수 분석 시스템

KOSPI 및 KOSDAQ 일반주식을 대상으로 외국인, 기관, 개인 투자자의 순매수 데이터를 수집하고 분석하는 Python 기반 주식 분석 시스템입니다.

현재 시스템은 운영 전 검증 단계이며, GitHub Actions를 이용한 자동 데이터 수집과 Streamlit 웹 대시보드 구축을 진행하고 있습니다.

---

## 1. 프로젝트 주요 기능

### 종목 데이터
- KOSPI 일반주식 목록 수집
- KOSDAQ 일반주식 목록 수집
- 종목코드 및 종목명 정규화
- 중복 종목 제거
- ETF, ETN 등 제외 대상 필터링
- 시장별 종목 구분
- 종목 목록 JSON 저장

### 투자자별 순매수 분석
- 외국인 순매수 분석
- 기관 순매수 분석
- 개인 순매수 분석
- 투자자별 순매수 금액 정렬
- 투자자별 순매수 수량 정렬
- 2개 이상 투자자 동시 순매수 검색
- 3개 투자자 동시 순매수 검색

### 주가 분석
- 최근 1개월 주가 이력
- 종목별 종가 차트
- 투자자별 수급과 주가 비교

### 웹 대시보드
- 종목명 검색
- 종목코드 검색
- KOSPI / KOSDAQ 필터
- 투자자별 순매수 랭킹
- 데스크탑 HTS형 데이터 테이블
- 모바일 카드형 화면

---

## 2. 기술 스택

| 구성 | 기술 |
|---|---|
| 개발 언어 | Python 3.12 |
| 종목 데이터 | KRX |
| 증권 데이터 | 네이버 증권 데이터 |
| HTTP 통신 | Requests |
| 데이터 처리 | Pandas |
| 데이터 저장 | JSON |
| 데이터 검증 | Python |
| 웹 프레임워크 | Streamlit |
| 차트 | Plotly |
| 병렬 처리 | ThreadPoolExecutor |
| 자동 실행 | GitHub Actions |
| 배포 | Streamlit Community Cloud |

---

## 3. 프로젝트 구조

```text
kr-stock-flow-v2/
│
├── .github/
│   └── workflows/
│       └── daily-collection.yml
│
├── data/
│   ├── .gitkeep
│   ├── stock_list.json
│   ├── ranking.json
│   └── price_history.json
│
├── app.py
├── app_new.py
├── analyzer.py
├── api_check.py
├── collector.py
├── config.py
├── data_processor.py
├── data_validator.py
├── investor_collector.py
├── main.py
├── naver_client.py
├── price_collector.py
├── stock_universe.py
├── storage.py
├── utils.py
│
├── requirements.txt
├── README.md
└── .gitignore
```

---

## 4. 설치 방법

Python 3.12 이상을 권장합니다.

저장소를 다운로드하거나 Clone 합니다.

```bash
git clone https://github.com/사용자명/kr-stock-flow-v2.git

cd kr-stock-flow-v2
```

필요한 라이브러리를 설치합니다.

```bash
python -m pip install --upgrade pip

pip install -r requirements.txt
```

---

## 5. 종목 목록 수집

현재 우선 검증 중인 기능입니다.

실행 명령:

```bash
python stock_universe.py
```

주요 작업:

1. KRX 종목 목록 요청
2. KOSPI 및 KOSDAQ 데이터 확인
3. 종목코드 정규화
4. 일반주식 필터링
5. 중복 종목 제거
6. 시장별 종목 수 검증
7. JSON 파일 저장

저장 위치:

```text
data/stock_list.json
```

저장 데이터 예시:

```json
{
  "updated_at": "2026-12-09T16:30:00+09:00",
  "total_count": 0,
  "markets": {
    "KOSPI": 0,
    "KOSDAQ": 0
  },
  "stocks": []
}
```

위 데이터는 구조 설명을 위한 예시이며 실제 수집 결과가 아닙니다.

---

## 6. 투자자별 데이터 수집

전체 데이터 수집:

```bash
python collector.py
```

수집 대상:

- 외국인
- 기관
- 개인
- 종목별 최근 주가

주요 처리:

- 종목별 데이터 수집
- API 요청 속도 제어
- 재시도 처리
- 병렬 처리
- 기존 데이터와 신규 데이터 병합
- 수집 성공률 확인
- JSON 원자적 저장

현재 수집 설정은 다음과 같습니다.

| 항목 | 설정 |
|---|---|
| 동시 작업 | 2개 |
| 종목별 재시도 | 1회 |
| 최소 성공률 | 50% |
| 요청 간격 | config.py 설정 |
| 데이터 저장 | JSON |

수집에 실패한 종목은 기존 데이터가 존재할 경우 기존 데이터를 유지하도록 구성합니다.

---

## 7. 데이터 파일

| 파일 | 설명 |
|---|---|
| stock_list.json | KOSPI 및 KOSDAQ 종목 목록 |
| ranking.json | 투자자별 순매수 데이터 |
| price_history.json | 종목별 주가 이력 |

데이터는 JSON 형식으로 저장합니다.

---

## 8. 데이터 검증

실행 명령:

```bash
python data_validator.py
```

검증 항목:

- JSON 형식 확인
- 종목코드 확인
- 종목명 확인
- 시장 구분 확인
- 투자자 유형 확인
- 순매수 금액 확인
- 순매수 수량 확인
- 주가 데이터 날짜 확인
- 중복 데이터 확인
- 필수 데이터 누락 확인

---

## 9. Streamlit 웹 화면 실행

실행 명령:

```bash
streamlit run app.py
```

웹 브라우저에서 Streamlit 화면을 확인합니다.

주요 화면:

### 데스크탑
- HTS형 데이터 테이블
- 투자자별 순매수 랭킹
- 종목 검색
- 시장별 필터
- 상세 주가 차트

### 모바일
- 종목별 카드
- 간편 검색
- 시장별 필터
- 투자자별 순매수 확인

---

## 10. GitHub Actions 자동 수집

워크플로 파일:

```text
.github/workflows/daily-collection.yml
```

기본 실행 예약:

```yaml
schedule:
  - cron: "30 7 * * 1-5"
```

한국 시간 기준 평일 오후 4시 30분을 목표로 설정했습니다.

GitHub Actions는 UTC 기준으로 실행됩니다.

주요 실행 순서:

1. 저장소 Checkout
2. Python 3.12 설치
3. requirements.txt 설치
4. collector.py 실행
5. data_validator.py 실행
6. data 폴더 변경사항 확인
7. 데이터 변경 시 Commit 및 Push

GitHub 저장소의 Actions 메뉴에서 수동 실행도 가능합니다.

---

## 11. 현재 개발 및 검증 진행 상황

<text color="success" weight="semibold">개발 진행 중</text>

| 항목 | 상태 |
|---|---|
| 프로젝트 기본 구조 | 완료 |
| Python 3.12 환경 | 구성 |
| 데이터 저장 구조 | 구현 |
| 투자자별 수급 수집 | 구현 및 검증 중 |
| 주가 데이터 수집 | 구현 및 검증 중 |
| 종목 목록 수집 | KRX 요청 오류 수정 중 |
| 종목 데이터 검증 | 검증 중 |
| GitHub Actions | 실행 테스트 중 |
| Streamlit 화면 | 테스트 예정 |
| Streamlit Cloud 배포 | 예정 |

### 현재 확인된 문제

2026년 12월 9일 GitHub Actions 실행 중 다음 오류가 발생했습니다.

```text
HTTPError:
400 Client Error: Bad Request

https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd
```

문제 원인 확인을 위해 다음 사항을 점검하고 있습니다.

- KRX 요청 파라미터
- KRX 조회 경로
- HTTP 요청 헤더
- KRX 응답 JSON 구조
- KOSPI 및 KOSDAQ 시장 구분
- 종목 유형 필터링

현재 수정된 stock_universe.py는 통합 시장 조회 방식으로 테스트할 예정입니다.

아직 KRX 종목 목록 수집 성공이 확인되지 않았으므로 운영 환경에서 정상 작동한다고 판단하지 않습니다.

---

## 12. GitHub 테스트 진행 순서

운영 전 다음 순서로 검증합니다.

### 1단계: 종목 목록 수집

```bash
python stock_universe.py
```

확인 사항:

- KRX 요청 성공
- KOSPI 종목 목록 확보
- KOSDAQ 종목 목록 확보
- 전체 종목 수 확인
- stock_list.json 저장

### 2단계: API 연결 확인

```bash
python api_check.py
```

확인 사항:

- 네이버 증권 API 연결
- 응답 데이터 구조
- 투자자별 데이터 필드
- 주가 데이터 필드

### 3단계: 전체 데이터 수집

```bash
python collector.py
```

확인 사항:

- 투자자별 데이터 수집
- 종목별 주가 수집
- 성공률 확인
- JSON 저장

### 4단계: 데이터 검증

```bash
python data_validator.py
```

### 5단계: 웹 화면 실행

```bash
streamlit run app.py
```

### 6단계: GitHub Actions 자동 실행

- 수동 실행 테스트
- 데이터 생성 확인
- Commit 및 Push 확인
- 예약 실행 확인

### 7단계: Streamlit Cloud 배포

- GitHub 저장소 연결
- app.py 지정
- requirements.txt 설치 확인
- 실제 데이터 표시 확인
- 모바일 화면 확인

---

## 13. 운영 전 필수 검증 사항

- [ ] KRX 전체 일반주식 목록 확보
- [ ] KOSPI 종목 목록 검증
- [ ] KOSDAQ 종목 목록 검증
- [ ] ETF 및 ETN 제외 확인
- [ ] 네이버 증권 API 응답 확인
- [ ] 투자자별 순매수 금액 단위 확인
- [ ] 투자자별 순매수 수량 단위 확인
- [ ] 주가 데이터 날짜 검증
- [ ] 전체 종목 수집 성공률 확인
- [ ] JSON 데이터 무결성 확인
- [ ] GitHub Actions 실행 성공
- [ ] 자동 Commit 및 Push 확인
- [ ] Streamlit 화면 정상 출력
- [ ] 모바일 화면 확인

---

## 14. 운영 정책

1. 정상 수집된 데이터만 갱신합니다.
2. 수집 실패 시 기존 데이터 보존을 우선합니다.
3. 비정상적으로 적은 종목 목록은 저장하지 않습니다.
4. 데이터 형식 오류가 발생하면 검증 단계에서 중단합니다.
5. 투자자별 데이터와 주가 데이터는 독립적으로 수집합니다.
6. API 요청 간격과 재시도 횟수를 관리합니다.
7. GitHub Actions 실행 결과를 확인한 후 운영에 적용합니다.

---

## 15. 투자 유의사항

본 시스템은 투자자별 순매수 데이터와 주가 흐름을 분석하기 위한 참고용 도구입니다.

순매수 데이터만으로 주가 상승이나 하락을 예측할 수 없습니다.

실제 투자 판단 시 기업 실적, 재무 상태, 시장 상황 및 기타 투자 위험을 함께 고려해야 합니다.

본 시스템은 자동 매매 기능을 제공하지 않습니다.

---

## 16. 프로젝트 목표

최종 목표는 KOSPI 및 KOSDAQ 일반주식 전체를 대상으로 투자자별 순매수 데이터를 자동 수집하고, 이를 웹 대시보드에서 실시간에 가까운 형태로 분석할 수 있는 국내 주식 수급 분석 시스템을 구축하는 것입니다.

**현재는 운영 전 검증 단계이며, 종목 목록 수집부터 순차적으로 테스트를 진행합니다.**
