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

    raise ValueError(f"dealTrendInfos 누락 (keys
