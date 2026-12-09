
from pathlib import Path
from zoneinfo import ZoneInfo

# 프로젝트 경로
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# 국내 주식시장
MARKETS = ("KOSPI", "KOSDAQ")

# 한국 시간
KST = ZoneInfo("Asia/Seoul")

# 네이버 증권 API
NAVER_BASE_URL = "https://m.stock.naver.com/api/stock"

NAVER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0.0.0 "
        "Safari/537.36"
    ),
    "Referer": "https://m.stock.naver.com/",
}

# API 요청 설정
REQUEST_TIMEOUT = (5, 20)
REQUEST_RETRIES = 3

# 데이터 파일
RANKING_FILE = DATA_DIR / "ranking.json"
PRICE_FILE = DATA_DIR / "realtime_prices.json"

