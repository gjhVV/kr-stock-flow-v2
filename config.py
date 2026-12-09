
from pathlib import Path
from datetime import timezone, timedelta

# ==========================================
# 프로젝트 경로
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"

STOCK_LIST_FILE = DATA_DIR / "stock_list.json"
RANKING_FILE = DATA_DIR / "ranking.json"
PRICE_HISTORY_FILE = DATA_DIR / "price_history.json"

# ==========================================
# 한국 시간
# ==========================================

KST = timezone(timedelta(hours=9))

# ==========================================
# 국내 주식 시장
# ==========================================

MARKETS = [
    "KOSPI",
    "KOSDAQ",
]

# ==========================================
# 투자자 구분
# ==========================================

INVESTORS = [
    "외국인",
    "기관",
    "개인",
]

# ==========================================
# 네이버 증권 API
# ==========================================

NAVER_BASE_URL = (
    "https://m.stock.naver.com/api/stock"
)

NAVER_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://m.stock.naver.com/",
    "Accept": "application/json",
}

# ==========================================
# API 요청 설정
# ==========================================

REQUEST_TIMEOUT = 15

REQUEST_RETRIES = 3

REQUEST_DELAY = 0.25

# ==========================================
# 주가 데이터 설정
# ==========================================

PRICE_HISTORY_DAYS = 45

PRICE_HISTORY_LIMIT = 60

# ==========================================
# 투자자 데이터 수집 설정
# ==========================================

INVESTOR_COLLECTION_DELAY = 0.25

# 동시에 실행할 작업 수
MAX_WORKERS = 3

# ==========================================
# 데이터 검증 설정
# ==========================================

MIN_EXPECTED_STOCKS = 100

MIN_EXPECTED_PRICE_RECORDS = 2
