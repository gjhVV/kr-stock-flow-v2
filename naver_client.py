
import math
import re
import time
import threading

import requests

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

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


# ==========================================
# 스레드별 Session
# ==========================================

_thread_local = threading.local()


def get_session():
    if not hasattr(_thread_local, "session"):
        session = requests.Session()
        session.headers.update(NAVER_HEADERS)
        _thread_local.session = session

    return _thread_local.session


# ==========================================
# 종목 코드 검증
# ==========================================

def normalize_code(value):
    code = str(value or "").strip().upper()

    if re.fullmatch(r"\d{1,6}", code):
        code = code.zfill(6)

    if not re.fullmatch(r"\d{6}", code):
        raise ValueError(f"잘못된 종목 코드: {value}")

    if code == "000000":
        raise ValueError(f"잘못된 종목 코드: {value}")

    return code


# ==========================================
# 숫자 변환
# ==========================================

def parse_number(value):
    if value is None:
        return None

    try:
        number = float(
            str(value).replace(",", "").strip()
        )

        if not math.isfinite(number):
            return None

        return number

    except (ValueError, TypeError):
        return None


# ==========================================
# 날짜 변환
# ==========================================

def parse_date(value):
    if not value:
        return None

    try:
        return date.fromisoformat(
            str(value).strip()[:10]
        )
    except (ValueError, TypeError):
        return None


# ==========================================
# 공통 API 요청
# ==========================================

def request_json(
    endpoint,
    params=None,
    timeout=REQUEST_TIMEOUT,
    retries=REQUEST_RETRIES,
):
    url = f"{NAVER_BASE_URL}/{endpoint}"

    session = get_session()
    last_error = None

    for attempt in range(retries + 1):
        try:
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

        except (
            requests.RequestException,
            ValueError,
        ) as error:

            last_error = error

            print(
                f"[NAVER API] "
                f"{attempt + 1}/{retries + 1} 실패: {error}",
                flush=True,
            )

            if attempt < retries:
                status = getattr(
                    getattr(error, "response", None),
                    "status_code",
                    None,
                )

                if status == 429:
                    delay = min(5 * (attempt + 1), 15)
                elif status and status >= 500:
                    delay = min(3 * (attempt + 1), 10)
                else:
                    delay = min(attempt + 1, 5)

                time.sleep(delay)

    raise RuntimeError(
        f"네이버 API 요청 실패: {last_error}"
    )


# ==========================================
# 투자자별 거래 데이터
# ==========================================

def get_investor_data(code):
    code = normalize_code(code)

    data = request_json(
        f"{code}/integration"
    )

    if not isinstance(data, dict):
        raise ValueError(
            f"투자자 데이터 형식 오류: {code}"
        )

    trend = data.get("dealTrendInfos")

    if not isinstance(trend, list):
        raise ValueError(
            f"dealTrendInfos 누락: {code}"
        )

    return trend


# ==========================================
# 최근 주가 데이터
# ==========================================

def get_price_history(code):
    code = normalize_code(code)

    params = {
        "pageSize": PRICE_HISTORY_LIMIT,
        "page": 1,
    }

    data = request_json(
        f"{code}/price",
        params=params,
    )

    if not isinstance(data, list):
        raise ValueError(
            f"주가 데이터 형식 오류: {code}"
        )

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

        if traded_date is None:
            continue

        if close is None or close <= 0:
            continue

        if not start_date <= traded_date <= today:
            continue

        date_string = traded_date.isoformat()

        history[date_string] = {
            "date": date_string,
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


# ==========================================
# 최신 종가 정보
# ==========================================

def get_latest_price(code):
    history = get_price_history(code)

    latest = history[-1]

    previous = (
        history[-2]
        if len(history) >= 2
        else None
    )

    close = latest["close"]

    previous_close = (
        previous["close"]
        if previous
        else None
    )

    change = (
        close - previous_close
        if previous_close
        else None
    )

    change_rate = (
        change / previous_close * 100
        if previous_close
        else None
    )

    return {
        "code": normalize_code(code),
        "price": close,
        "previous_close": previous_close,
        "change": change,
        "change_rate": change_rate,
        "date": latest["date"],
        "price_history": history,
    }


# ==========================================
# 연결 테스트
# ==========================================

def test_connection(code="005930"):
    print("네이버 증권 API 연결 테스트")

    code = normalize_code(code)

    trend = get_investor_data(code)

    print(
        f"투자자 데이터 확보: {len(trend)}개"
    )

    price = get_latest_price(code)

    print(
        f"최근 종가: {price['price']:,.0f}원"
    )

    print(
        f"거래일: {price['date']}"
    )

    return True


if __name__ == "__main__":
    try:
        test_connection()

        print("API 연결 테스트 성공")

    except Exception as error:
        print(f"API 연결 테스트 실패: {error}")
