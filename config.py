
from pathlib import Path
from datetime import timezone, timedelta

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

STOCK_LIST_FILE = DATA_DIR / "stock_list.json"
RANKING_FILE = DATA_DIR / "ranking.json"
PRICE_HISTORY_FILE = DATA_DIR / "price_history.json"

KST = timezone(timedelta(hours=9))

MARKETS = ["KOSPI", "KOSDAQ"]
INVESTORS = ["외국인", "기관", "개인"]

NAVER_BASE_URL = "https://m.stock.naver.com/api/stock"

NAVER_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://m.stock.naver.com/",
}

REQUEST_TIMEOUT = 15
REQUEST_RETRIES = 3
REQUEST_DELAY = 0.25

PRICE_HISTORY_DAYS = 45
PRICE_HISTORY_LIMIT = 60

MIN_EXPECTED_STOCKS = 100

APP_TITLE = "국내 주식 수급 분석"
APP_ICON = "📈"
PAGE_LAYOUT = "wide"
