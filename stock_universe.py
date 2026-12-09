
import requests

from config import (
    NAVER_API_BASE,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://m.stock.naver.com/",
}


def get_stock_list():
    """
    KOSPI + KOSDAQ 일반주식 목록 수집.

    거래소 종목 목록 API의 응답 구조가 변경되면
    검증 후 수정할 수 있도록 예외를 명확히 처리한다.
    """

    url = f"{NAVER_API_BASE}/stock/exchange"

    stocks = []

    for market in ("KOSPI", "KOSDAQ"):
        params = {
            "exchange": market,
        }

        response = requests.get(
            url,
            params=params,
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, list):
            raise ValueError(
                f"{market} 종목 목록 응답 형식 오류"
            )

        for item in data:
            if not isinstance(item, dict):
                continue

            code = str(item.get("itemCode", "")).strip()
            name = str(item.get("stockName", "")).strip()

            if not code or not name:
                continue

            if len(code) != 6 or not code.isdigit():
                continue

            stocks.append({
                "code": code,
                "name": name,
                "market": market,
            })

    unique = {
        stock["code"]: stock
        for stock in stocks
    }

    result = sorted(
        unique.values(),
        key=lambda x: x["code"]
    )

    if not result:
        raise RuntimeError(
            "유효한 종목 목록을 수집하지 못했습니다."
        )

    return result
