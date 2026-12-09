
import logging
import threading
import time

import requests

from requests.adapters import HTTPAdapter

from config import (
    NAVER_BASE_URL,
    NAVER_HEADERS,
    REQUEST_TIMEOUT,
    REQUEST_RETRIES,
    REQUEST_DELAY,
    PRICE_HISTORY_LIMIT,
)

from utils import (
    normalize_code,
    parse_number,
    parse_date,
    today_korea,
)

from datetime import timedelta

logger = logging.getLogger(__name__)

_thread_local = threading.local()


def get_session():

    if not hasattr(_thread_local, "session"):

        session = requests.Session()
        session.headers.update(NAVER_HEADERS)

        adapter = HTTPAdapter(
            pool_connections=4,
            pool_maxsize=4,
        )

        session.mount("https://", adapter)

        _thread_local.session = session

    return _thread_local.session


def request_json(endpoint, params=None):

    url = f"{NAVER_BASE_URL}/{endpoint}"

    last_error = None

    for attempt in range(REQUEST_RETRIES + 1):

        try:

            if REQUEST_DELAY > 0:
                time.sleep(REQUEST_DELAY)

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

            logger.warning(
                "NAVER API 실패: %s - %s",
                endpoint,
                error,
            )

            if attempt < REQUEST_RETRIES:

                delay = min(2 ** attempt, 15)

                if getattr(
                    getattr(error, "response", None),
                    "status_code",
                    None,
                ) == 429:
                    delay = min(5 * (2 ** attempt), 30)

                time.sleep(delay)

    raise RuntimeError(
        f"네이버 API 요청 실패: {last_error}"
    )


def get_investor_data(code):

    code = normalize_code(code)

    if not code:
        raise ValueError("잘못된 종목 코드")

    data = request_json(
        f"{code}/integration"
    )

    if not isinstance(data, dict):
        raise ValueError("투자자 응답 형식 오류")

    trend = data.get("dealTrendInfos")

    if not isinstance(trend, list):
        raise ValueError("dealTrendInfos 누락")

    return trend


def get_stock_integration(code):

    return {
        "dealTrendInfos": get_investor_data(code)
    }


def get_stock_prices(
    code,
    page_size=PRICE_HISTORY_LIMIT,
):

    code = normalize_code(code)

    if not code:
        raise ValueError("잘못된 종목 코드")

    page_size = min(
        max(int(page_size), 1),
        100,
    )

    data = request_json(
        f"{code}/price",
        params={
            "pageSize": page_size,
            "page": 1,
        },
    )

    if not isinstance(data, list):
        raise ValueError("주가 응답 형식 오류")

    return data


def get_price_history(
    code,
    page_size=PRICE_HISTORY_LIMIT,
):

    code = normalize_code(code)

    rows = get_stock_prices(
        code,
        page_size,
    )

    today = today_korea()
    start_date = today - timedelta(days=45)

    history = {}

    for item in rows:

        if not isinstance(item, dict):
            continue

        traded_date = parse_date(
            item.get("localTradedAt")
        )

        close = parse_number(
            item.get("closePrice")
        )

        if traded_date is None or close is None:
            continue

        if close <= 0:
            continue

        if not start_date <= traded_date <= today:
            continue

        key = traded_date.isoformat()

        history[key] = {
            "date": key,
            "close": close,
        }

    result = sorted(
        history.values(),
        key=lambda item: item["date"],
    )

    if len(result) < 2:
        raise RuntimeError(
            f"주가 데이터 부족: {code}"
        )

    return result


def get_latest_price(code):

    history = get_price_history(code)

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
        "investor_count": len(
            get_investor_data(code)
        ),
        "price": get_latest_price(code),
    }


def close_session():

    session = getattr(
        _thread_local,
        "session",
        None,
    )

    if session:

        session.close()

        del _thread_local.session


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
    )

    try:
        print(test_connection())

    finally:
        close_session()
