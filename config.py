
from pathlib import Path
from zoneinfo import ZoneInfo

# 프로젝트 기본 경로
BASE_DIR = Path(__file__).resolve().parent

# 데이터 저장 경로
DATA_DIR = BASE_DIR / "data"

# 한국 시간
KST = ZoneInfo("Asia/Seoul")

# 수집 대상 시장
MARKETS = ("KOSPI", "KOSDAQ")

# 일반주식만 수집
STOCK_TYPE = "COMMON"

# 네이버 증권 API
NAVER_API_BASE = "https://m.stock.naver.com/api"

# 요청 설정
REQUEST_TIMEOUT = 15
MAX_RETRIES = 2

# 전체 종목 수집 시 요청 간격
REQUEST_DELAY = 0.3

# 주가 데이터 기간
PRICE_HISTORY_DAYS = 45

# 데이터 파일
RANKING_FILE = DATA_DIR / "ranking.json"
PRICE_FILE = DATA_DIR / "realtime_prices.json"
