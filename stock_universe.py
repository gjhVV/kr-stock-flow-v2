
import json
import logging
import re

from datetime import datetime
from functools import lru_cache

import requests

from config import (
    DATA_DIR,
    STOCK_LIST_FILE,
    MARKETS,
    KST,
    REQUEST_TIMEOUT,
    REQUEST_RETRIES,
)

logger = logging.getLogger(__name__)

KRX_BASE_URL = (
    "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
)

KRX_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://data.krx.co.kr/",
    "Content-Type": "application/x-www-form-urlencoded",
}

MIN_EXPECTED_STOCKS = 100


def normalize_code(value):

    if value is None:
        return None

    code = str(value).strip().upper()

    if re.fullmatch(r"\d+\.0", code):
        code = code[:-2]

    if not re.fullmatch(r"\d{1,6}", code):
        return None

    code = code.zfill(6)

    return None if code == "000000" else code


def normalize_stock(row):

    if not isinstance(row, dict):
        return None

    code = normalize_code(
        row.get("code") or row.get("종목코드")
    )

    name = str(
        row.get("name") or row.get("종목명") or ""
    ).strip()

    market = str(
        row.get("market") or row.get("시장구분") or ""
    ).strip().upper()

    stock_type = str(
        row.get("stock_type") or row.get("종목구분") or ""
    ).strip().upper()

    if not code or not name:
        return None

    if market not in MARKETS:
        return None

    # KRX 응답의 실제 유형값 확인 전에는
    # 확인되지 않은 유형을 일반주식으로 간주하지 않음
    allowed_types = {
        "COMMON",
        "일반주식",
        "보통주",
        "주권",
    }

    if stock_type not in allowed_types:
        return None

    return {
        "code": code,
        "name": name,
        "market": market,
        "stock_type": "COMMON",
    }


def deduplicate_stocks(rows):

    stocks = {}

    for row in rows:

        stock = normalize_stock(row)

        if stock:
            stocks.setdefault(stock["code"], stock)

    return sorted(
        stocks.values(),
        key=lambda x: (x["market"], x["code"]),
    )


def market_summary(stocks):

    return {
        market: sum(
            stock["market"] == market
            for stock in stocks
        )
        for market in MARKETS
    }


def fetch_krx_market(market):

    if market not in MARKETS:
        raise ValueError(f"지원하지 않는 시장: {market}")

    params = {
        "bld": "dbms/MDC/STAT/standard/MDCSTAT01901",
        "mktId": "STK" if market == "KOSPI" else "KSQ",
        "share": "1",
        "csvxls_isNo": "false",
    }

    last_error = None

    with requests.Session() as session:

        for attempt in range(REQUEST_RETRIES + 1):

            try:

                response = session.post(
                    KRX_BASE_URL,
                    headers=KRX_HEADERS,
                    data=params,
                    timeout=REQUEST_TIMEOUT,
                )

                response.raise_for_status()

                payload = response.json()

                if not isinstance(payload, dict):
                    raise ValueError("KRX 응답 형식 오류")

                rows = payload.get("OutBlock_1")

                if not isinstance(rows, list):
                    raise ValueError(
                        "KRX OutBlock_1 응답 누락"
                    )

                result = []

                for row in rows:

                    stock = normalize_stock({
                        "code": row.get("ISU_SRT_CD"),
                        "name": row.get("ISU_ABBRV"),
                        "market": market,
                        "stock_type": row.get(
                            "KIND_STKCERT_TP_NM"
                        ),
                    })

                    if stock:
                        result.append(stock)

                if not result:
                    raise ValueError(
                        f"{market} 일반주식 데이터 없음"
                    )

                return result

            except Exception as error:

                last_error = error

                logger.warning(
                    "%s 수집 실패 %s/%s: %s",
                    market,
                    attempt + 1,
                    REQUEST_RETRIES + 1,
                    error,
                )

    raise RuntimeError(
        f"{market} 수집 최종 실패: {last_error}"
    )


def fetch_stock_universe():

    all_stocks = []

    for market in MARKETS:

        stocks = fetch_krx_market(market)

        if len(stocks) < 10:
            raise RuntimeError(
                f"{market} 종목 수 비정상: {len(stocks)}"
            )

        all_stocks.extend(stocks)

    stocks = deduplicate_stocks(all_stocks)

    if len(stocks) < MIN_EXPECTED_STOCKS:
        raise RuntimeError("전체 종목 수 부족")

    return stocks


def save_stock_universe(stocks):

    stocks = deduplicate_stocks(stocks)

    if len(stocks) < MIN_EXPECTED_STOCKS:
        raise ValueError("종목 수 부족")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    payload = {
        "updated_at": datetime.now(KST).isoformat(),
        "total_count": len(stocks),
        "markets": market_summary(stocks),
        "stocks": stocks,
    }

    temp_file = STOCK_LIST_FILE.with_suffix(".json.tmp")

    try:

        with temp_file.open("w", encoding="utf-8") as file:

            json.dump(
                payload,
                file,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )

            file.flush()

        temp_file.replace(STOCK_LIST_FILE)

    finally:

        if temp_file.exists():
            temp_file.unlink()

    clear_stock_cache()

    return payload


@lru_cache(maxsize=1)
def _load_stock_cache():

    if not STOCK_LIST_FILE.exists():
        return ()

    with STOCK_LIST_FILE.open(
        "r",
        encoding="utf-8",
    ) as file:

        payload = json.load(file)

    stocks = deduplicate_stocks(
        payload.get("stocks", [])
    )

    if not stocks:
        raise ValueError("유효한 종목 목록 없음")

    return tuple(
        dict(stock)
        for stock in stocks
    )


def load_stock_universe():

    return [
        dict(stock)
        for stock in _load_stock_cache()
    ]


def get_stock_universe():

    return load_stock_universe()


def clear_stock_cache():

    _load_stock_cache.cache_clear()


def update_stock_universe():

    stocks = fetch_stock_universe()

    return save_stock_universe(stocks)


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    payload = update_stock_universe()

    print(payload["total_count"])
    print(payload["markets"])
