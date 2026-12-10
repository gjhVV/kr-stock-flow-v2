from datetime import timedelta
import logging
import threading
import time

import requests
from requests.adapters import HTTPAdapter

from config import (
    NAVER_BASE_URL,
    NAVER_HEADERS,
    PRICE_HISTORY_LIMIT,
    REQUEST_DELAY,
    REQUEST_RETRIES,
    REQUEST_TIMEOUT,
)
from utils import (
    normalize_code,
    parse_date,
    parse_number,
    today_korea,
)

logger = logging.getLogger(__name__)

_thread_local = threading.local()


def get_session():
    if not hasattr(_thread_local, "session"):
        session = requests.Session()
        session.headers.update(NAVER_HEADERS)

        adapter = HTTPAdapter(
            pool_connections=16,
            pool_maxsize=16,
        )

        session.mount("https://", adapter)
        _thread_local.session = session

    return _thread_local.session


def request_json(endpoint, params=None, delay: float | None = None):
    url = f"{NAVER_BASE_URL}/{endpoint}"
    last_error = None
    effective_delay = REQUEST_DELAY if delay is None else delay

    for attempt in range(REQUEST_RETRIES + 1):
        try:
            if effective_delay > 0:
                time.sleep(effective_delay)

            response = get_session().get(
                url,
                params=params,
                timeout=(5, REQUEST_TIMEOUT),
            )
            response.raise_for_status()

            data = response.json()
            if data is None:
                raise ValueError("빈 API 응답")

            return data

        except (requests.RequestException, ValueError) as error:
            last_error = error
            status_code = getattr(getattr(error, "response", None), "status_code", None)
            logger.debug(
                "NAVER API 재시도 (%s/%s): %s - %s",
                attempt + 1,
                REQUEST_RETRIES + 1,
                endpoint,
                error,
            )

            if attempt < REQUEST_RETRIES:
                backoff = min(2 ** attempt, 5)
                if status_code == 429:
                    backoff = min(5 * (2 ** attempt), 15)
                time.sleep(backoff)

    raise RuntimeError(f"네이버 API 요청 실패 ({endpoint}): {last_error}")


def _extract_trend_list(data: dict) -> list:
    if not isinstance(data, dict):
        raise ValueError(f"투자자 응답 형식 오류: {type(data).__name__}")

    for key in ("dealTrendInfos", "investorTrendInfos", "trends"):
        val = data.get(key)
        if isinstance(val, list):
            return val

    raise ValueError(f"dealTrendInfos 누락 (keys={list(data.keys())[:8]})")


def get_investor_data(code, delay: float | None = 0.0):
    code = normalize_code(code)
    if not code:
        raise ValueError("잘못된 종목 코드")

    data = request_json(f"{code}/integration", delay=delay)
    return _extract_trend_list(data)


def get_stock_integration(code, delay: float | None = 0.0):
    return {
        "dealTrendInfos": get_investor_data(code, delay=delay)
    }


def get_stock_prices(
    code,
    page_size=PRICE_HISTORY_LIMIT,
    delay: float | None = 0.0,
):
    code = normalize_code(code)
    if not code:
        raise ValueError("잘못된 종목 코드")

    page_size = min(max(int(page_size), 1), 100)

    data = request_json(
        f"{code}/price",
        params={
            "pageSize": page_size,
            "page": 1,
        },
        delay=delay,
    )

    if not isinstance(data, list):
        raise ValueError(f"주가 응답 형식 오류: {type(data).__name__}")

    return data


def get_price_history(
    code,
    page_size=PRICE_HISTORY_LIMIT,
    delay: float | None = 0.0,
):
    code = normalize_code(code)
    rows = get_stock_prices(code, page_size, delay=delay)

    today = today_korea()
    start_date = today - timedelta(days=45)

    history = {}

    for item in rows:
        if not isinstance(item, dict):
            continue

        traded_date = parse_date(item.get("localTradedAt"))
        close = parse_number(item.get("closePrice"))

        if traded_date is None or close is None or close <= 0:
            continue

        if not start_date <= traded_date <= today:
            continue

        key = traded_date.isoformat()
        history[key] = {
            "date": key,
            "close": close,
        }

    result = sorted(history.values(), key=lambda item: item["date"])

    if len(result) < 2:
        raise RuntimeError(f"주가 데이터 부족: {code}")

    return result


def get_latest_price(code, delay: float | None = 0.0):
    history = get_price_history(code, delay=delay)
    latest = history[-1]
    previous = history[-2]
    change = latest["close"] - previous["close"]

    return {
        "code": normalize_code(code),
        "price": latest["close"],
        "previous_close": previous["close"],
        "change": change,
        "change_rate": (
            change / previous["close"] * 100
            if previous["close"] > 0
            else None
        ),
        "date": latest["date"],
        "price_history": history,
    }


def test_connection(code="005930"):
    return {
        "investor_count": len(get_investor_data(code)),
        "price": get_latest_price(code),
    }


def close_session():
    session = getattr(_thread_local, "session", None)
    if session:
        session.close()
        del _thread_local.session


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        print(test_connection())
    finally:
        close_session()
