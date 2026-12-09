
import threading
import time

import requests

from config import (
    NAVER_BASE_URL,
    NAVER_HEADERS,
    REQUEST_TIMEOUT,
    REQUEST_RETRIES,
)


_thread_local = threading.local()


def get_session():
    """스레드별 HTTP 세션 생성"""

    if not hasattr(_thread_local, "session"):
        session = requests.Session()
        session.headers.update(NAVER_HEADERS)
        _thread_local.session = session

    return _thread_local.session


def request_json(url, params=None):
    """네이버 API JSON 요청 및 재시도"""

    session = get_session()
    last_error = None

    for attempt in range(REQUEST_RETRIES + 1):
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

            if attempt < REQUEST_RETRIES:
                delay = min(2 ** attempt, 8)
                time.sleep(delay)

    raise RuntimeError(
        f"네이버 API 요청 실패: {last_error}"
    )


def normalize_code(code):
    """국내 주식 종목 코드 검증"""

    value = str(code or "").strip().upper()

    if value.isdigit() and len(value) <= 6:
        value = value.zfill(6)

    if len(value) != 6 or not value.isalnum():
        raise ValueError(f"잘못된 종목 코드: {code}")

    if value == "000000":
        raise ValueError(f"잘못된 종목 코드: {code}")

    return value


def get_stock_integration(code):
    """종목별 투자자 수급 데이터 조회"""

    code = normalize_code(code)

    url = f"{NAVER_BASE_URL}/{code}/integration"

    data = request_json(url)

    if not isinstance(data, dict):
        raise ValueError(f"투자자 데이터 형식 오류: {code}")

    if not isinstance(data.get("dealTrendInfos"), list):
        raise ValueError(f"투자자 데이터 누락: {code}")

    return data


def get_stock_prices(code, page_size=60):
    """종목별 과거 주가 데이터 조회"""

    code = normalize_code(code)

    url = f"{NAVER_BASE_URL}/{code}/price"

    data = request_json(
        url,
        params={
            "pageSize": page_size,
            "page": 1,
        },
    )

    if not isinstance(data, list):
        raise ValueError(f"주가 데이터 형식 오류: {code}")

    return data

