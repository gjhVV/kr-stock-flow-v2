
import logging
import math
import re
import threading
import time

from datetime import date, datetime, timedelta

import requests

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config import (
    NAVER_BASE_URL,
    NAVER_HEADERS,
    REQUEST_TIMEOUT,
    REQUEST_RETRIES,
    REQUEST_DELAY,
    PRICE_HISTORY_DAYS,
    PRICE_HISTORY_LIMIT,
    KST,
)

logger = logging.getLogger(__name__)

_thread_local = threading.local()


def normalize_code(value):

    code = str(value or "").strip().upper()

    if re.fullmatch(r"\d+\.0", code):
        code = code[:-2]

    if not re.fullmatch(r"\d{1,6}", code):
        raise ValueError(f"잘못된 종목 코드: {value}")

    code = code.zfill(6)

    if code == "000000":
        raise ValueError("잘못된 종목 코드")

    return code


def get_session():

    if not hasattr(_thread_local, "session"):

        session = requests.Session()

        session.headers.update(NAVER_HEADERS)

        retry = Retry(
            total=0,
            connect=0,
            read=0,
            status=0,
        )

        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=4,
            pool_maxsize=4,
        )

        session.mount("https://", adapter)

        _thread_local.session = session

    return _thread_local.session


def parse_number(value):

    if value is None or isinstance(value, bool):
        return None

    try:

        result = float(
            str(value).replace(",", "").strip()
        )

        return result if math.isfinite(result) else None

    except (ValueError, TypeError, OverflowError):
        return None


def parse_date(value):

    if not value:
        return None

    try:
        return date.fromisoformat(
            str(value).strip()[:10]
        )

    except (ValueError, TypeError):
        return None


def request_json(
    endpoint,
    params=None,
    timeout=REQUEST_TIMEOUT,
    retries=REQUEST_RETRIES,
):

    url = f"{NAVER_BASE_URL}/{endpoint}"

    session = get_session()

    last_error = None

    for attempt in range(max(0, retries) + 1):

        try:

            if REQUEST_DELAY > 0:
                time.sleep(REQUEST_DELAY)

            response = session.get(
                url,
                params=params,
                timeout=(5, timeout),
            )

            response.raise_for_status()

            data = response.json()

            if data is None:
                raise ValueError("빈 API 응답")

            return data

        except (requests.RequestException, ValueError) as error:

            last_error = error

            response = getattr(error, "response", None)

            status = (
                response.status_code
                if response is not None
                else None
            )

            logger.warning(
                "NAVER API 실패: %s %s",
                endpoint,
                error,
            )

            if attempt < retries:

                delay = min(
                    2 ** attempt,
                    15,
                )

                if status == 429:
                    delay = min(5 * (2 ** attempt), 30)

                time.sleep(delay)

    raise RuntimeError(
        f"네이버 API 요청 실패: {last_error}"
    )


def get_investor_data(code):

    code = normalize_code(code)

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
    """기존 호출 코드와의 호환 함수"""

    return {
        "dealTrendInfos": get_investor_data(code)
    }


def get_price_history(code):

    code = normalize_code(code)

    data = request_json(
        f"{code}/price",
        params={
            "pageSize": PRICE_HISTORY_LIMIT,
            "page": 1,
        },
    )

    if not isinstance(data, list):
        raise ValueError("주가 데이터 형식 오류")

    today = datetime.now(KST).date()

    start_date = today - timedelta(
        days=PRICE_HISTORY_DAYS
    )

    history = {}

    for item in data:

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
        key=lambda x: x["date"],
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

    trend = get_investor_data(code)

    price = get_latest_price(code)

    return {
        "investor_count": len(trend),
        "price": price,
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

    logging.basicConfig(level=logging.INFO)

    print(test_connection())
    close_session()
