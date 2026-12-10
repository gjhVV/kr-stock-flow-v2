import argparse
import json
import logging
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
from pathlib import Path

import requests

from config import (
    DATA_DIR,
    INVESTORS,
    PRICE_HISTORY_FILE,
    RANKING_FILE,
    REQUEST_DELAY,
)
from stock_universe import (
    load_stock_universe,
    update_stock_universe,
)
from utils import (
    normalize_code,
    now_korea,
    parse_date,
    parse_number,
)

# ==========================================
# 환경설정 및 KIS Open API 설정
# ==========================================

KIS_APP_KEY = os.getenv("KIS_APP_KEY", "").strip()
KIS_APP_SECRET = os.getenv("KIS_APP_SECRET", "").strip()
KIS_IS_PAPER = os.getenv("KIS_IS_PAPER", "false").strip().lower() in {"1", "true", "yes"}

KIS_BASE_URL = os.getenv(
    "KIS_BASE_URL",
    "https://openapivts.koreainvestment.com:29443"
    if KIS_IS_PAPER
    else "https://openapi.koreainvestment.com:9443",
).rstrip("/")

KIS_INVESTOR_PATH = os.getenv(
    "KIS_INVESTOR_PATH",
    "/uapi/domestic-stock/v1/quotations/inquire-investor",
)
KIS_PRICE_PATH = os.getenv(
    "KIS_PRICE_PATH",
    "/uapi/domestic-stock/v1/quotations/inquire-daily-price",
)
KIS_INVESTOR_TR_ID = os.getenv("KIS_INVESTOR_TR_ID", "FHKST01010900")
KIS_PRICE_TR_ID = os.getenv("KIS_PRICE_TR_ID", "FHKST01010400")

# 수급 보관 거래일 수 (최근 N거래일만 유지하여 ranking.json 용량 안정화)
KEEP_TRADING_DAYS = int(os.getenv("KEEP_TRADING_DAYS", "10"))
KEEP_PRICE_DAYS = int(os.getenv("KEEP_PRICE_DAYS", "23"))

# KIS Open API 초당 호출 제한(TPS)을 고려한 안정적 속도 설정
INITIAL_WORKERS = int(os.getenv("AUTO_WORKERS_INIT", "8"))
MIN_WORKERS = int(os.getenv("AUTO_WORKERS_MIN", "2"))
MAX_WORKERS_LIMIT = int(os.getenv("AUTO_WORKERS_MAX", "12"))

BASE_DELAY = float(os.getenv("AUTO_BASE_DELAY", str(min(max(REQUEST_DELAY, 0.06), 0.12))))
MIN_DELAY = float(os.getenv("AUTO_MIN_DELAY", "0.04"))
MAX_DELAY = float(os.getenv("AUTO_MAX_DELAY", "1.50"))

WINDOW_SIZE = int(os.getenv("AUTO_WINDOW_SIZE", "80"))
MAX_STOCK_RETRIES = 2
RETRY_BACKOFF_SEC = 0.35
MIN_SUCCESS_RATIO = 0.30

DATE_KEYS = [
    "stck_bsop_date",
    "bsop_date",
    "bizdate",
    "localTradedAt",
    "tradeDate",
    "businessDate",
    "date",
]

CLOSE_KEYS = [
    "stck_clpr",
    "closePrice",
    "close",
    "prpr",
]

QUANTITY_KEYS = [
    "netBuyQuantity",
    "netBuyQty",
    "netBuyVolume",
    "netVolume",
    "netQuantity",
    "net_quantity",
    "prdy_vrss_vol",
]

AMOUNT_KEYS = [
    "netBuyAmount",
    "netAmount",
    "netBuyValue",
    "net_amount",
]

INVESTOR_MAPPING = {
    "FOREIGN": "외국인",
    "FRGN": "외국인",
    "INSTITUTION": "기관",
    "ORGN": "기관",
    "INDIVIDUAL": "개인",
    "PRSN": "개인",
    "외국인": "외국인",
    "기관": "기관",
    "개인": "개인",
}

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

_thread_local = threading.local()


# ==========================================
# KIS 인증 및 HTTP 클라이언트
# ==========================================


class KisApiClient:
    def __init__(self, app_key: str, app_secret: str, base_url: str):
        self.app_key = app_key
        self.app_secret = app_secret
        self.base_url = base_url
        self._lock = threading.Lock()
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0
        # Git 저장소(data/) 밖의 임시 디렉터리에 토큰 캐시 저장
        self._token_cache_file = Path(tempfile.gettempdir()) / "kr_stock_flow_kis_token.json"

    def _load_cached_token(self) -> str | None:
        if not self._token_cache_file.exists():
            return None
        try:
            payload = json.loads(self._token_cache_file.read_text(encoding="utf-8"))
            token = payload.get("access_token")
            exp = float(payload.get("expires_at", 0))
            if token and time.time() < exp - 120:
                self._access_token = token
                self._token_expires_at = exp
                return token
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None
        return None

    def _save_cached_token(self, token: str, expires_at: float):
        try:
            self._token_cache_file.write_text(
                json.dumps({"access_token": token, "expires_at": expires_at}),
                encoding="utf-8",
            )
        except OSError:
            pass

    def get_access_token(self, force_refresh: bool = False) -> str:
        if not self.app_key or not self.app_secret:
            raise RuntimeError("KIS_APP_KEY 또는 KIS_APP_SECRET 환경변수가 설정되지 않았습니다.")

        with self._lock:
            now = time.time()
            if not force_refresh and self._access_token and now < self._token_expires_at - 120:
                return self._access_token

            if not force_refresh:
                cached = self._load_cached_token()
                if cached:
                    return cached

            url = f"{self.base_url}/oauth2/tokenP"
            body = {
                "grant_type": "client_credentials",
                "appkey": self.app_key,
                "appsecret": self.app_secret,
            }
            resp = requests.post(url, json=body, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            token = data.get("access_token")
            if not token:
                raise RuntimeError(f"KIS 토큰 발급 실패 응답: {data}")

            expires_in = float(data.get("expires_in", 86400))
            expires_at = now + expires_in
            self._access_token = token
            self._token_expires_at = expires_at
            self._save_cached_token(token, expires_at)
            return token

    def _get_session(self) -> requests.Session:
        sess = getattr(_thread_local, "kis_session", None)
        if sess is None:
            sess = requests.Session()
            _thread_local.kis_session = sess
        return sess

    def close(self):
        sess = getattr(_thread_local, "kis_session", None)
        if sess is not None:
            sess.close()
            _thread_local.kis_session = None

    def get_json(self, path: str, tr_id: str, params: dict, retry_auth: bool = True) -> dict:
        token = self.get_access_token(force_refresh=False)
        headers = {
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {token}",
            "appkey": self.app_key,
            "appsecret": self.app_secret,
            "tr_id": tr_id,
            "custtype": "P",
        }
        url = f"{self.base_url}{path}"
        resp = self._get_session().get(url, headers=headers, params=params, timeout=12)

        if resp.status_code == 401 and retry_auth:
            self.get_access_token(force_refresh=True)
            return self.get_json
