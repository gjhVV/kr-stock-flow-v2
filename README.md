📈 투자자별 순매수 랭킹 (KR Stock Flow v2)
한국 주식 시장(KOSPI · KOSDAQ)의 투자자별(외국인 · 기관 · 개인) 3일 연속 순매수 종목을 추적하고, HTS 스타일의 대시보드에서 실시간으로 분석하는 프로젝트입니다.

✨ 주요 기능
1. KIS Open API 기반 자동 데이터 수집 (collector.py)
한국투자증권(KIS) Open API 연동: 일별 투자자 수급(FHKST01010900) 및 일별 주가(FHKST01010400)를 수집합니다.
적응형 호출 속도 제어 (AdaptiveRateController): 초당 호출 제한(TPS) 및 응답 성공률에 맞춰 워커 수와 요청 간격을 자동 조절합니다.
당일 미갱신 방어 및 Upsert 병합:
장 마감 후 당일 수급 데이터가 아직 반영되지 않은 경우 기존 데이터를 덮어쓰지 않고 보존합니다.
기존 (종목코드, 투자자, 거래일) 데이터에 신규 수집 데이터만 병합(Upsert)하여 연속 순매수 일수(streak)가 끊기지 않도록 유지합니다.
데이터 용량 최적화: 최근 10거래일(KEEP_TRADING_DAYS = 10) 수급 이력과 23거래일 주가 이력만 유지하여 GitHub 저장소 용량을 안정적으로 관리합니다.
2. GitHub Actions 일일 자동 수집 (.github/workflows/daily-collection.yml)
실행 스케줄: 애프터마켓 종료 후 평일 20:15 KST (UTC 11:15) 하루 1회 자동 실행 (workflow_dispatch 수동 실행 지원)
자동 검증 및 커밋: data_validator.py로 수집 데이터 무결성을 검증한 뒤 data/ 디렉터리를 자동 커밋·푸시합니다.
3. HTS 스타일 반응형 대시보드 (app.py & kis_realtime.py)
매수자 자유 선택 및 중복 구분:
전체, 외국인, 기관, 개인을 자유롭게 조합해 필터링할 수 있습니다.
3일 연속 순매수 요약 박스(전체, 2개 이상, 3개 모두)로 동시 순매수 종목을 한눈에 확인할 수 있습니다.
장중 실시간 현재가 지연 로딩 (09:00 ~ 15:30 KST):
정규장 시간대에는 화면 상단 10종목부터 우선 조회하고, 스크롤·드래그 시 뷰포트에 진입하는 종목을 IntersectionObserver로 감지해 순차 갱신합니다.
정규장 외 시간에는 불필요한 API 호출 없이 수집된 정규장 종가를 표시합니다.
반응형 레이아웃 자동 전환:
데스크탑(넓은 화면)에서는 정렬 가능한 HTS 테이블로, 모바일(좁은 화면)에서는 카드 뷰로 자동 전환됩니다.
🗂 프로젝트 구조
kr-stock-flow-v2/
├── .github/
│   └── workflows/
│       └── daily-collection.yml   # 평일 20:15 KST 자동 수집 워크플로우
├── data/
│   ├── stock_list.json            # KOSPI/KOSDAQ 일반주식 종목 목록
│   ├── ranking.json               # 최근 10거래일 투자자별 순매수 데이터
│   └── price_history.json         # 최근 23거래일 일별 종가 이력
├── app.py                         # Streamlit 메인 대시보드
├── collector.py                   # KIS Open API 일일 데이터 수집기
├── kis_realtime.py                # 장중 현재가 배치 조회 모듈
├── config.py                      # 경로 및 기본 설정 상수
├── stock_universe.py              # 국내 상장 종목 목록 관리
├── utils.py                       # 날짜/숫자/종목코드 정규화 유틸리티
├── data_validator.py              # 수집 데이터 무결성 검증 스크립트
├── requirements.txt               # Python 패키지 의존성
└── README.md
⚙️ 설치 및 환경변수 설정
1. 패키지 설치
pip install -r requirements.txt
2. KIS Open API 키 설정
한국투자증권 Open API 포털에서 발급받은 APP_KEY와 APP_SECRET을 환경변수 또는 Secrets에 등록합니다.

GitHub Actions (일일 자동 수집용)

저장소 Settings → Secrets and variables → Actions에 아래 시크릿 등록:
KIS_APP_KEY
KIS_APP_SECRET
Streamlit Cloud (장중 실시간 현재가 조회용)

앱 Settings → Secrets에 아래 내용 등록:
KIS_APP_KEY = "발급받은_APP_KEY"
KIS_APP_SECRET = "발급받은_APP_SECRET"
로컬 실행 시 환경변수 예시

export KIS_APP_KEY="발급받은_APP_KEY"
export KIS_APP_SECRET="발급받은_APP_SECRET"
🚀 실행 방법
수동 데이터 수집
python collector.py
당일 날짜 미갱신 방어를 무시하고 강제로 저장하려면 --force-write 옵션을 사용합니다:
python collector.py --force-write
대시보드 로컬 실행
streamlit run app.py
📝 참고 사항
모든 수급·주가 데이터는 투자 참고용이며, 최종 투자 판단의 책임은 사용자 본인에게 있습니다.
장중 실시간 현재가 조회는 평일 정규장(09:00 ~ 15:30 KST) 에만 활성화됩니다.
