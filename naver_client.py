
import re
import time
import math
import threading
import requests

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from config import (
    NAVER_API_BASE,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
    PRICE_HISTORY_DAYS,
)


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://m.stock.naver.com/",
}

_thread_local = threading.local()


def get_session():
    if not hasattr(_thread_local, "session"):
        session = requests.Session()
        session.headers.update(HEADERS)
        _thread_local.session = session

    return _thread_local.session


def normalize_code(code):
    code = str(code or "").strip().upper()

    if not re.fullmatch(r"[0-9A-Z]{6}", code):
        raise ValueError(f"잘못된 종목 코드: {code}")

    if code == "000000":
        raise ValueError(f"잘못된 종목 코드: {code}")

    return code


def parse_number(value):
    if value is None:
        return None

    try:
        number = float(
            str(value).replace(",", "").strip()
        )

        return number if math.isfinite(number) else None

    except (ValueError, TypeError):
        return None


def today_korea():
    return datetime.now(
        ZoneInfo("Asia/Seoul")
    ).date()


def request_json(url, params=None):
    session = get_session()
    last_error = None

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = session.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()
            data = response.json()

            if data is None:
                raise ValueError("빈 API 응답")

            return data

        except (requests.RequestException, ValueError) as error:
            last_error = error

            if attempt < MAX_RETRIES:
                time.sleep(min(2 ** attempt, 8))

    raise RuntimeError(
        f"네이버 API 요청 실패: {last_error}"
    )


def get_investor_data(code):
    code = normalize_code(code)

    url = (
        f"{NAVER_API_BASE}/stock/"
        f"{code}/integration"
    )

    data = request_json(url)

    if not isinstance(data, dict):
        raise ValueError(f"투자자 응답 오류: {code}")

    if not isinstance(data.get("dealTrendInfos"), list):
        raise ValueError(
            f"dealTrendInfos 누락: {code}"
        )

    return data


def get_monthly_price_data(code):
    code = normalize_code(code)

    url = (
        f"{NAVER_API_BASE}/stock/"
        f"{code}/price"
    )

    data = request_json(
        url,
        params={
            "pageSize": 60,
            "page": 1,
        },
    )

    if not isinstance(data, list):
        raise ValueError(f"주가 응답 오류: {code}")

    start_date = today_korea() - timedelta(
        days=PRICE_HISTORY_DAYS
    )

    history = {}

    for item in data:
        if not isinstance(item, dict):
            continue

        try:
            traded_date = date.fromisoformat(
                str(item.get("localTradedAt", ""))[:10]
            )
        except ValueError:
            continue

        close = parse_number(
            item.get("closePrice")
        )

        if close is None or close <= 0:
            continue

        if not start_date <= traded_date <= today_korea():
            continue

        history[traded_date.isoformat()] = {
            "date": traded_date.isoformat(),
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
