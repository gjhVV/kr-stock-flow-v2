
from pathlib import Path
from zoneinfo import ZoneInfo

# ==========================================
# 프로젝트 기본 설정
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parent

DATA_DIR = PROJECT_ROOT / "data"

DATA_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================
# 한국 시간
# ==========================================

KST = ZoneInfo("Asia/Seoul")


# ==========================================
# 국내 주식시장
# ==========================================

MARKETS = {
    "KOSPI": "코스피",
    "KOSDAQ": "코스닥",
}


# 일반주식만 수집
STOCK_TYPE = "COMMON"


# ==========================================
# 투자자 설정
# ==========================================

INVESTORS = [
    "외국인",
    "기관",
    "개인",
]


# ==========================================
# 데이터 파일
# ==========================================

RANKING_FILE = DATA_DIR / "ranking.json"

PRICE_HISTORY_FILE = DATA_DIR / "price_history.json"

REALTIME_PRICE_FILE = DATA_DIR / "realtime_prices.json"

STOCK_LIST_FILE = DATA_DIR / "stock_list.json"


# ==========================================
# 네이버 증권 API
# ==========================================

NAVER_BASE_URL = "https://m.stock.naver.com/api/stock"

NAVER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://m.stock.naver.com/",
}


# ==========================================
# API 통신 설정
# ==========================================

REQUEST_TIMEOUT = 15

REQUEST_RETRIES = 2

REQUEST_DELAY = 0.3


# ==========================================
# 주가 수집 설정
# ==========================================

PRICE_HISTORY_DAYS = 45

PRICE_HISTORY_LIMIT = 60


# ==========================================
# 자동 수집 설정
# ==========================================

COLLECTION_HOUR = 16

COLLECTION_MINUTE = 10

COLLECTION_WEEKDAYS = [0, 1, 2, 3, 4]


# ==========================================
# 화면 설정
# ==========================================

APP_TITLE = "국내 주식 투자자별 순매수 랭킹"

APP_ICON = "📈"

PAGE_LAYOUT = "wide"
