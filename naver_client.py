
import logging
import math
import re
import threading
import time

from datetime import date, datetime, timedelta
from functools import lru_cache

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

# ==========================================
# 종목 코드 검증
# ==========================================

def normalize_code(value):

    code = str(value or "").strip().upper()

    if re.fullmatch(r"\d+\.0", code):
        code = code[:-2]

    if re.fullmatch(r"\d{1,6}", code):
        code = code.zfill(6)

    if not re.fullmatch(r"\d{6}", code):
        raise ValueError(
            f"잘못된 종목 코드: {value}"
        )

    if code == "000000":
        raise ValueError(
            f"잘못된 종목 코드: {value}"
        )

    return code


# ==========================================
# 스레드별 HTTP Session
# ==========================================

def get_session():

    if not hasattr(_thread_local, "session"):

        session = requests.Session()

        session.headers.update(NAVER_HEADERS)

        retry = Retry(
            total=0,
            connect=0,
            read=0,
            redirect=0,
            status=0,
        )

        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=4,
            pool_maxsize=4,
        )

        session.mount(
            "https://",
            adapter,
        )

        session.mount(
            "http://",
            adapter,
        )

        _thread_local.session = session

    return _thread_local.session


# ==========================================
# 숫자 변환
# ==========================================

def parse_number(value):

    if value is None:
        return None

    try:

        result = float(
            str(value).replace(",", "").strip()
        )

        if not math.isfinite(result):
            return None

        return result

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

            if REQUEST_DELAY > 0:
                time.sleep(REQUEST_DELAY)

            response = session.get(
                url,
                params=params,
                timeout=(5, timeout),
            )

            response.raise_for_status()

            try:

                data = response.json()

            except ValueError as error:

                raise ValueError(
                    "API JSON 응답 파싱 실패"
                ) from error

            if data is None:
                raise ValueError(
                    "빈 API 응답"
                )

            return data

        except (
            requests.RequestException,
            ValueError,
        ) as error:

            last_error = error

            response = getattr(
                error,
                "response",
                None,
            )

            status = (
                response.status_code
                if response is not None
                else None
            )

            logger.warning(
                "NAVER API 실패: endpoint=%s attempt=%s status=%s error=%s",
                endpoint,
                attempt + 1,
                status,
                error,
            )

            if attempt < retries:

                if status == 429:

                    delay = min(
                        5 * (2 ** attempt),
                        30,
                    )

                elif status and status >= 500:

                    delay = min(
                        2 * (2 ** attempt),
                        15,
                    )

                else:

                    delay = min(
                        1 * (2 ** attempt),
                        10,
                    )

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

    previous = history[-2]

    close = latest["close"]

    previous_close = previous["close"]

    change = close - previous_close

    change_rate = (
        change / previous_close * 100
        if previous_close > 0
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


# ==========================================
# 연결 종료
# ==========================================

def close_session():

    session = getattr(
        _thread_local,
        "session",
        None,
    )

    if session is not None:

        session.close()

        del _thread_local.session


# ==========================================
# 실행 테스트
# ==========================================

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    try:

        test_connection()

        print("API 연결 테스트 성공")

    except Exception as error:

        print(
            f"API 연결 테스트 실패: {error}"
        )

        raise SystemExit(1)

    finally:

        close_session()
