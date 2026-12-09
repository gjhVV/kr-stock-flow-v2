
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

# KRX 데이터 포털의 종목 기본정보 다운로드 경로
KRX_BASE_URL = "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"

KRX_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://data.krx.co.kr/",
    "Content-Type": "application/x-www-form-urlencoded",
}

# 전체 시장의 일반주식 수가 비정상적으로 적으면 저장하지 않음
MIN_EXPECTED_STOCKS = 100


# ==========================================
# 종목 코드 정규화
# ==========================================

def normalize_code(value):

    if value is None:
        return None

    code = str(value).strip().upper()

    if re.fullmatch(r"\d+\.0", code):
        code = code[:-2]

    if not re.fullmatch(r"\d{1,6}", code):
        return None

    code = code.zfill(6)

    if code == "000000":
        return None

    return code


# ==========================================
# 종목 정보 정규화
# ==========================================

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

    allowed_types = {
        "COMMON",
        "일반주식",
        "보통주",
        "주권",
    }

    if stock_type not in allowed_types:
        return None

    # ETF, ETN, 스팩 등 명시적으로 확인되지 않은 유형은 제외
    if "ETF" in stock_type or "ETN" in stock_type:
        return None

    return {
        "code": code,
        "name": name,
        "market": market,
        "stock_type": "COMMON",
    }


# ==========================================
# 중복 제거
# ==========================================

def deduplicate_stocks(rows):

    stocks = {}

    for row in rows:

        stock = normalize_stock(row)

        if stock is None:
            continue

        code = stock["code"]

        if code not in stocks:
            stocks[code] = stock

    return sorted(
        stocks.values(),
        key=lambda item: (
            item["market"],
            item["code"],
        ),
    )


# ==========================================
# 시장별 통계
# ==========================================

def market_summary(stocks):

    return {
        market: sum(
            stock["market"] == market
            for stock in stocks
        )
        for market in MARKETS
    }


# ==========================================
# KRX 데이터 수집
# ==========================================

def fetch_krx_market(market):

    if market not in MARKETS:
        raise ValueError(
            f"지원하지 않는 시장: {market}"
        )

    # KRX 다운로드 요청
    params = {
        "bld": "dbms/MDC/STAT/standard/MDCSTAT01901",
        "mktId": "STK" if market == "KOSPI" else "KSQ",
        "share": "1",
        "csvxls_isNo": "false",
    }

    last_error = None

    for attempt in range(REQUEST_RETRIES + 1):

        try:

            response = requests.post(
                KRX_BASE_URL,
                headers=KRX_HEADERS,
                data=params,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()

            payload = response.json()

            rows = payload.get("OutBlock_1", [])

            if not isinstance(rows, list):
                raise ValueError(
                    "KRX 응답 데이터 구조 오류"
                )

            result = []

            for row in rows:

                stock = normalize_stock({
                    "code": row.get("ISU_SRT_CD"),
                    "name": row.get("ISU_ABBRV"),
                    "market": market,
                    "stock_type": row.get("KIND_STKCERT_TP_NM"),
                })

                if stock:
                    result.append(stock)

            if not result:
                raise ValueError(
                    f"{market} 일반주식 데이터가 없습니다."
                )

            return result

        except Exception as error:

            last_error = error

            logger.warning(
                "%s 종목 목록 요청 실패 (%s/%s): %s",
                market,
                attempt + 1,
                REQUEST_RETRIES + 1,
                error,
            )

    raise RuntimeError(
        f"{market} 종목 수집 최종 실패: {last_error}"
    )


# ==========================================
# 전체 종목 수집
# ==========================================

def fetch_stock_universe():

    all_stocks = []

    for market in MARKETS:

        logger.info(
            "%s 종목 목록 수집 시작",
            market,
        )

        stocks = fetch_krx_market(market)

        logger.info(
            "%s 수집 완료: %s개",
            market,
            len(stocks),
        )

        all_stocks.extend(stocks)

    stocks = deduplicate_stocks(all_stocks)

    if len(stocks) < MIN_EXPECTED_STOCKS:

        raise RuntimeError(
            "종목 수가 비정상적으로 적습니다. "
            "기존 종목 목록을 유지합니다."
        )

    return stocks


# ==========================================
# 원자적 저장
# ==========================================

def save_stock_universe(stocks):

    stocks = deduplicate_stocks(stocks)

    if len(stocks) < MIN_EXPECTED_STOCKS:

        raise ValueError(
            "종목 수가 부족하여 저장하지 않습니다."
        )

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    payload = {
        "updated_at": datetime.now(KST).isoformat(),
        "total_count": len(stocks),
        "markets": market_summary(stocks),
        "stocks": stocks,
    }

    temp_file = STOCK_LIST_FILE.with_suffix(
        ".json.tmp"
    )

    try:

        with temp_file.open(
            "w",
            encoding="utf-8",
        ) as file:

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


# ==========================================
# 종목 목록 로딩
# ==========================================

@lru_cache(maxsize=1)
def _load_stock_cache():

    if not STOCK_LIST_FILE.exists():
        return ()

    with STOCK_LIST_FILE.open(
        "r",
        encoding="utf-8",
    ) as file:

        payload = json.load(file)

    if not isinstance(payload, dict):
        raise ValueError(
            "종목 목록 JSON 형식 오류"
        )

    rows = payload.get("stocks", [])

    if not isinstance(rows, list):
        raise ValueError(
            "종목 목록 배열이 없습니다."
        )

    stocks = deduplicate_stocks(rows)

    if not stocks:
        raise ValueError(
            "유효한 일반주식이 없습니다."
        )

    return tuple(
        dict(stock)
        for stock in stocks
    )


def load_stock_universe():

    return [
        dict(stock)
        for stock in _load_stock_cache()
    ]


def clear_stock_cache():

    _load_stock_cache.cache_clear()


# ==========================================
# 시장별 종목 조회
# ==========================================

def get_market_stocks(stocks, market):

    market = market.upper()

    if market not in MARKETS:
        raise ValueError(
            f"지원하지 않는 시장: {market}"
        )

    return [
        stock
        for stock in stocks
        if stock["market"] == market
    ]


# ==========================================
# 종목 목록 갱신
# ==========================================

def update_stock_universe():

    stocks = fetch_stock_universe()

    payload = save_stock_universe(stocks)

    logger.info(
        "종목 목록 갱신 완료: %s개",
        payload["total_count"],
    )

    return payload


# ==========================================
# 실행
# ==========================================

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    print("KOSPI + KOSDAQ 일반주식 목록 갱신")

    try:

        payload = update_stock_universe()

        print("\n수집 완료")

        print(
            "전체 종목:",
            payload["total_count"],
        )

        for market, count in payload["markets"].items():

            print(
                f"{market}: {count}개"
            )

    except Exception as error:

        print(
            "\n종목 목록 갱신 실패:",
            error,
        )

        raise SystemExit(1)
