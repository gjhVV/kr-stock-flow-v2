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

# KIS 투자자 API 순매수 거래대금 단위 배율 (백만 원 단위 -> 원 단위: 1,000,000)
KIS_INVESTOR_AMT_MULTIPLIER = float(os.getenv("KIS_INVESTOR_AMT_MULTIPLIER", "1000000"))

# 3일 연속 순매수 판정 및 최근 흐름 확인에 충분한 보관 거래일 수 (기본 6일)
KEEP_TRADING_DAYS = int(os.getenv("KEEP_TRADING_DAYS", "6"))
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
            return self.get_json(path=path, tr_id=tr_id, params=params, retry_auth=False)

        resp.raise_for_status()
        payload = resp.json()

        rt_cd = str(payload.get("rt_cd", "0"))
        if rt_cd != "0":
            msg_cd = payload.get("msg_cd", "")
            msg1 = payload.get("msg1", "")
            raise RuntimeError(f"KIS API 오류 [{msg_cd}] {msg1}")

        return payload

    def fetch_investor_trend(self, code: str) -> list[dict]:
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": code,
        }
        payload = self.get_json(
            path=KIS_INVESTOR_PATH,
            tr_id=KIS_INVESTOR_TR_ID,
            params=params,
        )
        output = payload.get("output") or payload.get("output1") or payload.get("output2") or []
        if isinstance(output, dict):
            return [output]
        return output if isinstance(output, list) else []

    def fetch_daily_prices(self, code: str) -> list[dict]:
        end_date = now_korea().strftime("%Y%m%d")
        start_date = (now_korea() - timedelta(days=40)).strftime("%Y%m%d")
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": code,
            "FID_INPUT_DATE_1": start_date,
            "FID_INPUT_DATE_2": end_date,
            "FID_PERIOD_DIV_CODE": "D",
            "FID_ORG_ADJ_PRC": "0",
        }
        payload = self.get_json(
            path=KIS_PRICE_PATH,
            tr_id=KIS_PRICE_TR_ID,
            params=params,
        )
        output = payload.get("output2") or payload.get("output") or []
        if isinstance(output, dict):
            return [output]
        return output if isinstance(output, list) else []


_kis_client = KisApiClient(
    app_key=KIS_APP_KEY,
    app_secret=KIS_APP_SECRET,
    base_url=KIS_BASE_URL,
)


# ==========================================
# 속도 제어 및 파싱 유틸리티
# ==========================================


class AdaptiveRateController:
    def __init__(
        self,
        init_workers: int = INITIAL_WORKERS,
        min_workers: int = MIN_WORKERS,
        max_workers: int = MAX_WORKERS_LIMIT,
        init_delay: float = BASE_DELAY,
        min_delay: float = MIN_DELAY,
        max_delay: float = MAX_DELAY,
        window_size: int = WINDOW_SIZE,
    ):
        self.lock = threading.Lock()
        self.min_workers = max(1, min_workers)
        self.max_workers = max(self.min_workers, max_workers)
        self.current_workers = min(max(init_workers, self.min_workers), self.max_workers)

        self.min_delay = max(0.0, min_delay)
        self.max_delay = max(self.min_delay, max_delay)
        self.current_delay = min(max(init_delay, self.min_delay), self.max_delay)

        self.window_size = max(20, window_size)
        self.window_total = 0
        self.window_failures = 0
        self.throttle_hits = 0

    def get_delay(self) -> float:
        with self.lock:
            return self.current_delay

    def get_target_workers(self) -> int:
        with self.lock:
            return self.current_workers

    def record_outcome(self, success: bool, throttled: bool = False):
        with self.lock:
            self.window_total += 1
            if not success:
                self.window_failures += 1
            if throttled:
                self.throttle_hits += 1
                old_workers = self.current_workers
                old_delay = self.current_delay
                self.current_workers = max(self.min_workers, self.current_workers - 1)
                self.current_delay = min(self.max_delay, round(self.current_delay * 1.4 + 0.05, 4))
                if (old_workers, old_delay) != (self.current_workers, self.current_delay):
                    logger.info(
                        "[KIS 자동최적화-감속] workers %s->%s, delay %.3fs->%.3fs",
                        old_workers,
                        self.current_workers,
                        old_delay,
                        self.current_delay,
                    )

            if self.window_total >= self.window_size:
                fail_rate = self.window_failures / self.window_total
                old_workers = self.current_workers
                old_delay = self.current_delay

                if fail_rate >= 0.15 or self.throttle_hits > 0:
                    self.current_workers = max(self.min_workers, self.current_workers - 1)
                    self.current_delay = min(self.max_delay, round(self.current_delay * 1.3 + 0.03, 4))
                    reason = f"실패율 {fail_rate:.1%}"
                elif fail_rate <= 0.02 and self.throttle_hits == 0:
                    self.current_workers = min(self.max_workers, self.current_workers + 1)
                    self.current_delay = max(self.min_delay, round(self.current_delay * 0.9, 4))
                    reason = f"안정({fail_rate:.1%})"
                else:
                    reason = f"유지({fail_rate:.1%})"

                if (old_workers, old_delay) != (self.current_workers, self.current_delay):
                    logger.info(
                        "[KIS 자동최적화-%s] workers %s->%s, delay %.3fs->%.3fs",
                        reason,
                        old_workers,
                        self.current_workers,
                        old_delay,
                        self.current_delay,
                    )

                self.window_total = 0
                self.window_failures = 0
                self.throttle_hits = 0


def _is_throttle_error(error: Exception | None) -> bool:
    if error is None:
        return False
    msg = str(error).lower()
    return any(
        token in msg
        for token in ("429", "too many", "rate", "egw00201", "초당", "forbidden", "403", "503", "timeout")
    )


def wait_request_interval(delay: float):
    if delay <= 0:
        return
    last_time = getattr(_thread_local, "last_request_time", 0.0)
    now = time.monotonic()
    wait = delay - (now - last_time)
    if wait > 0:
        time.sleep(wait)
    _thread_local.last_request_time = time.monotonic()


def find_value(data: dict, keys: list[str]):
    if not isinstance(data, dict):
        return None
    for key in keys:
        value = data.get(key)
        if value is not None and value != "":
            return value
    return None


def normalize_investor(value):
    if value is None:
        return None
    text = str(value).strip()
    return INVESTOR_MAPPING.get(text.upper(), INVESTOR_MAPPING.get(text))


def ensure_stock_universe(skip_update: bool = False):
    logger.info("국내 주식 종목 목록 확인")
    stocks = []

    try:
        loaded = load_stock_universe()
        if isinstance(loaded, list) and loaded:
            stocks = loaded
            logger.info("기존 종목 목록 확인: %s개", len(stocks))
    except Exception as error:
        logger.warning("기존 종목 목록 읽기 실패: %s", error)
        stocks = []

    if not skip_update:
        try:
            logger.info("종목 목록 갱신 시작")
            payload = update_stock_universe()
            if isinstance(payload, dict):
                logger.info(
                    "종목 목록 갱신 완료: 전체 %s개 | 시장별: %s",
                    payload.get("total_count"),
                    payload.get("markets"),
                )
            refreshed = load_stock_universe()
            if isinstance(refreshed, list) and refreshed:
                stocks = refreshed
        except Exception as error:
            logger.exception("종목 목록 갱신 실패")
            if not stocks:
                raise RuntimeError("종목 목록 확보 실패") from error
            logger.warning("기존 종목 목록으로 진행: %s개", len(stocks))

    if not stocks:
        raise RuntimeError("수집 대상 종목이 없습니다.")

    market_counts = {}
    for stock in stocks:
        market = stock.get("market", "UNKNOWN")
        market_counts[market] = market_counts.get(market, 0) + 1

    logger.info("최종 수집 대상: %s개 | 시장별: %s", len(stocks), market_counts)
    return stocks


def filter_shard_stocks(stocks, shard: int = 0, total_shards: int = 1):
    if total_shards <= 1:
        return stocks
    if shard < 0 or shard >= total_shards:
        raise ValueError(f"잘못된 shard 값: {shard}")
    filtered = [stock for idx, stock in enumerate(stocks) if idx % total_shards == shard]
    logger.info("샤드 분할: %s/%s -> %s개 종목", shard + 1, total_shards, len(filtered))
    return filtered


def load_json(path):
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as error:
        logger.error("기존 데이터 읽기 실패: %s - %s", path, error)
        return {}


def _extract_kis_investor_pair(item: dict, prefix: str):
    qty_keys = [
        f"{prefix}_ntby_qty",
        f"{prefix}_pure_buy_qty",
        f"{prefix}_net_buy_qty",
    ]
    amt_keys = [
        f"{prefix}_ntby_tr_pbmn",
        f"{prefix}_ntby_amt",
        f"{prefix}_pure_buy_amt",
    ]
    buy_qty_keys = [f"{prefix}_shnu_vol", f"{prefix}_buy_qty"]
    sell_qty_keys = [f"{prefix}_seln_vol", f"{prefix}_sell_qty"]
    buy_amt_keys = [f"{prefix}_shnu_tr_pbmn", f"{prefix}_buy_amt"]
    sell_amt_keys = [f"{prefix}_seln_tr_pbmn", f"{prefix}_sell_amt"]

    qty = parse_number(find_value(item, qty_keys))
    if qty is None:
        b_qty = parse_number(find_value(item, buy_qty_keys))
        s_qty = parse_number(find_value(item, sell_qty_keys))
        if b_qty is not None and s_qty is not None:
            qty = b_qty - s_qty

    raw_amt = parse_number(find_value(item, amt_keys))
    if raw_amt is None:
        b_amt = parse_number(find_value(item, buy_amt_keys))
        s_amt = parse_number(find_value(item, sell_amt_keys))
        if b_amt is not None and s_amt is not None:
            raw_amt = b_amt - s_amt

    # KIS 투자자 거래대금은 백만 원 단위로 내려오므로 원(₩) 단위로 환산
    amt = round(raw_amt * KIS_INVESTOR_AMT_MULTIPLIER, 0) if raw_amt is not None else None
    return qty, amt


def _normalize_ranking_row(row: dict) -> dict | None:
    if not isinstance(row, dict):
        return None
    code = normalize_code(row.get("code"))
    inv = normalize_investor(row.get("investor"))
    name = str(row.get("name") or "").strip()
    market = str(row.get("market") or "").strip().upper()
    dt = str(row.get("date") or "")[:10]
    if not code or not inv or not dt:
        return None

    qty_num = parse_number(row.get("net_quantity"))
    amt_num = parse_number(row.get("net_amount"))

    return {
        "code": code,
        "name": name or code,
        "market": market or "KOSPI",
        "investor": inv,
        "net_quantity": qty_num if qty_num is not None else 0.0,
        "net_amount": amt_num if amt_num is not None else 0.0,
        "date": dt,
    }


def collect_investor_rows(stock, trend):
    rows = []
    if not isinstance(trend, list):
        raise ValueError("투자자 데이터 배열 오류")

    code = normalize_code(stock.get("code")) or str(stock.get("code", "")).zfill(6)
    name = str(stock.get("name", "")).strip() or code
    market = str(stock.get("market") or "KOSPI").strip().upper()
    today = now_korea().date()

    prefix_map = {
        "외국인": "frgn",
        "기관": "orgn",
        "개인": "prsn",
    }

    for item in trend:
        if not isinstance(item, dict):
            continue

        traded_date = parse_date(find_value(item, DATE_KEYS))
        if traded_date is None or traded_date > today:
            continue

        date_str = traded_date.isoformat()
        close_price = parse_number(find_value(item, CLOSE_KEYS))

        matched_any_prefix = False
        for inv, prefix in prefix_map.items():
            qty, amt = _extract_kis_investor_pair(item, prefix)
            if qty is None and amt is None:
                continue
            matched_any_prefix = True
            final_qty = qty if qty is not None else 0.0
            if amt is not None:
                final_amt = amt
            elif close_price is not None and close_price > 0:
                final_amt = round(final_qty * close_price, 0)
            else:
                final_amt = 0.0

            rows.append({
                "code": code,
                "name": name,
                "market": market,
                "investor": inv,
                "net_quantity": final_qty,
                "net_amount": final_amt,
                "date": date_str,
            })

        if matched_any_prefix:
            continue

        investor = (
            item.get("investorCode")
            or item.get("investorName")
            or item.get("investor")
            or item.get("name")
        )
        investor_name = normalize_investor(investor)
        if investor_name not in INVESTORS:
            continue

        quantity = parse_number(find_value(item, QUANTITY_KEYS))
        raw_amount = parse_number(find_value(item, AMOUNT_KEYS))
        if quantity is None and raw_amount is None:
            continue

        final_qty = quantity if quantity is not None else 0.0
        if raw_amount is not None:
            final_amt = round(raw_amount * KIS_INVESTOR_AMT_MULTIPLIER, 0)
        elif close_price is not None and close_price > 0:
            final_amt = round(final_qty * close_price, 0)
        else:
            final_amt = 0.0

        rows.append({
            "code": code,
            "name": name,
            "market": market,
            "investor": investor_name,
            "net_quantity": final_qty,
            "net_amount": final_amt,
            "date": date_str,
        })

    dedup = {}
    for row in rows:
        dedup[(row["code"], row["investor"], row["date"])] = row
    return list(dedup.values())


def normalize_price_history_rows(raw_history):
    if not isinstance(raw_history, list):
        return []
    by_date = {}
    for item in raw_history:
        if not isinstance(item, dict):
            continue
        dt = parse_date(find_value(item, DATE_KEYS))
        close_val = parse_number(find_value(item, CLOSE_KEYS))
        if dt is not None and close_val is not None and close_val > 0:
            d_str = dt.isoformat()
            by_date[d_str] = {"date": d_str, "close": close_val}
    return [by_date[d] for d in sorted(by_date)][-KEEP_PRICE_DAYS:]


def index_old_ranking(payload):
    if not isinstance(payload, dict):
        return {}
    raw_list = payload.get("rows") if isinstance(payload.get("rows"), list) else payload.get("stocks", [])
    if not isinstance(raw_list, list):
        return {}
    result = {}
    for row in raw_list:
        norm = _normalize_ranking_row(row)
        if norm:
            result[(norm["code"], norm["investor"], norm["date"])] = norm
    return result


def get_latest_ranking_date(payload) -> str:
    indexed = index_old_ranking(payload)
    dates = [dt for (_, _, dt) in indexed.keys() if dt]
    return max(dates) if dates else ""


def index_old_prices(payload):
    stocks = payload.get("stocks", {})
    return stocks if isinstance(stocks, dict) else {}


def _fetch_investor(stock, controller: AdaptiveRateController):
    code = stock["code"]
    last_error = None
    for attempt in range(MAX_STOCK_RETRIES + 1):
        try:
            wait_request_interval(controller.get_delay())
            trend = _kis_client.fetch_investor_trend(code)
            rows = collect_investor_rows(stock, trend)
            if not rows:
                sample = trend[0] if isinstance(trend, list) and trend else None
                raise ValueError(f"유효한 KIS 투자자 데이터 없음 (sample={sample})")
            return rows, None
        except Exception as error:
            last_error = error
            if attempt < MAX_STOCK_RETRIES:
                time.sleep(RETRY_BACKOFF_SEC * (attempt + 1))
    return None, last_error


def _fetch_price(stock, controller: AdaptiveRateController):
    code = stock["code"]
    last_error = None
    for attempt in range(MAX_STOCK_RETRIES + 1):
        try:
            wait_request_interval(controller.get_delay())
            raw_hist = _kis_client.fetch_daily_prices(code)
            history = normalize_price_history_rows(raw_hist)
            if not history:
                raise ValueError("유효한 KIS 주가 이력 없음")
            return {
                "code": code,
                "name": stock["name"],
                "market": stock["market"],
                "price_history": history,
                "latest": history[-1],
            }, None
        except Exception as error:
            last_error = error
            if attempt < MAX_STOCK_RETRIES:
                time.sleep(RETRY_BACKOFF_SEC * (attempt + 1))
    return None, last_error


def collect_one_stock(stock, controller: AdaptiveRateController):
    code = stock["code"]
    investor_rows, investor_error = _fetch_investor(stock, controller)
    price_result, price_error = _fetch_price(stock, controller)

    success = investor_rows is not None or price_result is not None
    throttled = _is_throttle_error(investor_error) or _is_throttle_error(price_error)
    controller.record_outcome(success=success, throttled=throttled)

    return {
        "code": code,
        "name": stock["name"],
        "investor_rows": investor_rows,
        "price": price_result,
        "investor_error": investor_error,
        "price_error": price_error,
        "success": success,
    }


def merge_ranking(old_payload, new_results):
    merged_map = index_old_ranking(old_payload)

    for item in new_results:
        inv_rows = item.get("investor_rows")
        if not inv_rows:
            continue
        for row in inv_rows:
            norm = _normalize_ranking_row(row)
            if norm:
                merged_map[(norm["code"], norm["investor"], norm["date"])] = norm

    all_dates = sorted({dt for (_, _, dt) in merged_map.keys() if dt})
    keep_dates = set(all_dates[-KEEP_TRADING_DAYS:]) if KEEP_TRADING_DAYS > 0 else set(all_dates)

    rows = [
        merged_map[k]
        for k in sorted(merged_map.keys(), key=lambda x: (x[2], x[0], x[1]))
        if k[2] in keep_dates
    ]
    return rows


def merge_prices(old_payload, new_results):
    old_prices = index_old_prices(old_payload)
    result = dict(old_prices)
    for item in new_results:
        code = item["code"]
        if item["price"] is not None:
            prev = result.get(code, {})
            prev_hist = normalize_price_history_rows(prev.get("price_history")) if isinstance(prev, dict) else []
            new_hist = normalize_price_history_rows(item["price"].get("price_history"))
            by_d = {h["date"]: h for h in prev_hist}
            for h in new_hist:
                by_d[h["date"]] = h
            combined = [by_d[d] for d in sorted(by_d)][-KEEP_PRICE_DAYS:]
            result[code] = {
                **item["price"],
                "price_history": combined,
                "latest": combined[-1] if combined else item["price"].get("latest"),
            }
    return result


def should_skip_ranking_overwrite(
    old_ranking: dict,
    merged_rows: list[dict],
    force_write: bool = False,
) -> tuple[bool, str]:
    if force_write:
        return False, "강제 저장(--force-write) 활성화"

    old_latest = get_latest_ranking_date(old_ranking)
    new_dates = [str(r.get("date") or "")[:10] for r in merged_rows if r.get("date")]
    new_latest = max(new_dates) if new_dates else ""

    now_kst = now_korea()
    today_str = now_kst.date().isoformat()
    is_weekday = now_kst.weekday() < 5
    after_market_close = (now_kst.hour, now_kst.minute) >= (15, 35)

    if old_latest and new_latest <= old_latest and is_weekday and after_market_close:
        return True, f"최신 거래일 미갱신(기존={old_latest}, 수집={new_latest})"

    if is_weekday and after_market_close and new_latest != today_str:
        return True, f"당일({today_str}) 수급 데이터 미반영(수집 최신일={new_latest or '없음'})"

    return False, "최신 거래일 갱신 확인됨"


def collect_all_stocks(
    init_workers: int = INITIAL_WORKERS,
    shard: int = 0,
    total_shards: int = 1,
    skip_universe_update: bool = False,
):
    all_stocks = ensure_stock_universe(skip_update=skip_universe_update)
    stocks = filter_shard_stocks(all_stocks, shard=shard, total_shards=total_shards)

    if not stocks:
        raise RuntimeError("수집 대상 종목이 없습니다.")

    old_ranking = load_json(RANKING_FILE)
    old_prices = load_json(PRICE_HISTORY_FILE)
    controller = AdaptiveRateController(init_workers=init_workers)

    logger.info(
        "KIS API 수집 시작: %s개 종목 | workers=%s | delay=%.3fs | 보관거래일=%s일",
        len(stocks),
        controller.current_workers,
        controller.current_delay,
        KEEP_TRADING_DAYS,
    )

    results = []
    success_count = 0
    failure_count = 0
    logged_err_samples = 0
    start_time = time.monotonic()
    total = len(stocks)
    processed = 0
    idx = 0

    while idx < total:
        active_workers = controller.get_target_workers()
        batch_size = max(active_workers * 6, 32)
        batch = stocks[idx : idx + batch_size]
        idx += len(batch)

        with ThreadPoolExecutor(max_workers=active_workers) as executor:
            futures = {executor.submit(collect_one_stock, stock, controller): stock for stock in batch}

            for future in as_completed(futures):
                processed += 1
                stock = futures[future]
                try:
                    item = future.result()
                    results.append(item)
                    if item["success"]:
                        success_count += 1
                    else:
                        failure_count += 1

                    if (item["investor_error"] is not None or item["price_error"] is not None) and logged_err_samples < 5:
                        logged_err_samples += 1
                        logger.warning(
                            "[진단샘플 %s/5] %s %s | investor_err=%r | price_err=%r",
                            logged_err_samples,
                            stock["code"],
                            stock["name"],
                            item["investor_error"],
                            item["price_error"],
                        )

                    if processed % 250 == 0 or processed == total or not item["success"]:
                        logger.info(
                            "[%s/%s] %s %s | 수급:%s 주가:%s | workers=%s delay=%.3fs",
                            processed,
                            total,
                            stock["code"],
                            stock["name"],
                            "성공" if item["investor_rows"] is not None else "실패",
                            "성공" if item["price"] is not None else "실패",
                            controller.get_target_workers(),
                            controller.get_delay(),
                        )
                except Exception:
                    failure_count += 1
                    controller.record_outcome(success=False, throttled=False)
                    logger.exception("%s 작업 오류", stock["code"])

    elapsed = time.monotonic() - start_time
    ratio = success_count / total if total else 0

    logger.info(
        "수집 완료 | 성공 %s | 실패 %s | 최종 workers=%s delay=%.3fs | 소요 %.1f초",
        success_count,
        failure_count,
        controller.get_target_workers(),
        controller.get_delay(),
        elapsed,
    )

    if ratio < MIN_SUCCESS_RATIO:
        raise RuntimeError(f"전체 성공률({ratio:.1%})이 기준({MIN_SUCCESS_RATIO:.0%})보다 낮습니다.")

    ranking_rows = merge_ranking(old_ranking, results)
    price_data = merge_prices(old_prices, results)

    fresh_ranking_count = sum(item["investor_rows"] is not None for item in results)
    fresh_price_count = sum(item["price"] is not None for item in results)

    if not ranking_rows and not price_data:
        raise RuntimeError("저장할 데이터가 없습니다.")

    return {
        "old_ranking": old_ranking,
        "ranking": ranking_rows,
        "prices": price_data,
        "success_count": success_count,
        "failure_count": failure_count,
        "total_count": total,
        "investor_success_count": fresh_ranking_count,
        "price_success_count": fresh_price_count,
        "elapsed_seconds": round(elapsed, 2),
    }


def save_collection_result(
    result,
    shard: int = 0,
    total_shards: int = 1,
    force_write: bool = False,
):
    updated_at = now_korea().isoformat(timespec="seconds")

    if total_shards > 1:
        ranking_target = DATA_DIR / f"ranking_shard_{shard}.json"
        price_target = DATA_DIR / f"price_history_shard_{shard}.json"
    else:
        ranking_target = RANKING_FILE
        price_target = PRICE_HISTORY_FILE

    skip_ranking, reason = should_skip_ranking_overwrite(
        old_ranking=result.get("old_ranking") or {},
        merged_rows=result["ranking"],
        force_write=force_write,
    )

    if skip_ranking:
        logger.warning("수급 랭킹 파일 덮어쓰기 방어 발동: %s (기존 %s 유지)", reason, ranking_target.name)
    else:
        logger.info("수급 랭킹 저장 진행: %s (총 %s행)", reason, len(result["ranking"]))
        ranking_payload = {
            "updated_at": updated_at,
            "total_count": result["total_count"],
            "success_count": result["success_count"],
            "failure_count": result["failure_count"],
            "investor_success_count": result["investor_success_count"],
            "rows": result["ranking"],
        }
        temp = ranking_target.with_suffix(".json.tmp")
        try:
            ranking_target.parent.mkdir(parents=True, exist_ok=True)
            with temp.open("w", encoding="utf-8") as file:
                json.dump(ranking_payload, file, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                file.flush()
            temp.replace(ranking_target)
        finally:
            if temp.exists():
                temp.unlink()
        size_mb = ranking_target.stat().st_size / (1024 * 1024)
        logger.info("수급 데이터 저장 완료: %s (%.2f MB)", ranking_target.name, size_mb)

    price_payload = {
        "updated_at": updated_at,
        "total_count": len(result["prices"]),
        "success_count": result["price_success_count"],
        "stocks": result["prices"],
    }
    p_temp = price_target.with_suffix(".json.tmp")
    try:
        price_target.parent.mkdir(parents=True, exist_ok=True)
        with p_temp.open("w", encoding="utf-8") as file:
            json.dump(price_payload, file, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            file.flush()
        p_temp.replace(price_target)
    finally:
        if p_temp.exists():
            p_temp.unlink()
    logger.info("주가 데이터 저장 완료: %s", price_target.name)


def parse_args():
    parser = argparse.ArgumentParser(description="KR Stock Flow Collector (KIS Open API)")
    parser.add_argument("--workers", type=int, default=INITIAL_WORKERS)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--total-shards", type=int, default=1)
    parser.add_argument("--skip-universe-update", action="store_true")
    parser.add_argument("--force-write", action="store_true", help="당일 날짜 미갱신이어도 수급 파일 강제 저장")
    return parser.parse_args()


def main():
    args = parse_args()
    start = time.monotonic()
    logger.info("국내 주식 데이터 수집 시작 (shard=%s/%s)", args.shard + 1, args.total_shards)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    try:
        result = collect_all_stocks(
            init_workers=args.workers,
            shard=args.shard,
            total_shards=args.total_shards,
            skip_universe_update=args.skip_universe_update,
        )
        save_collection_result(
            result,
            shard=args.shard,
            total_shards=args.total_shards,
            force_write=args.force_write,
        )
        logger.info(
            "전체 작업 완료 | 수급 성공 %s | 주가 성공 %s | 소요 %.1f초",
            result["investor_success_count"],
            result["price_success_count"],
            time.monotonic() - start,
        )
    finally:
        _kis_client.close()


if __name__ == "__main__":
    main()
