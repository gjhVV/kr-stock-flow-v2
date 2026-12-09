
import json
import logging
import re
import time

import requests

from datetime import datetime
from functools import lru_cache

from config import (
    DATA_DIR,
    STOCK_LIST_FILE,
    MARKETS,
    KST,
    REQUEST_TIMEOUT,
    REQUEST_RETRIES,
    MIN_EXPECTED_STOCKS,
)


# ==========================================
# 기본 설정
# ==========================================

logger = logging.getLogger(__name__)

NAVER_BASE_URL = (
    "https://m.stock.naver.com/api/stocks/marketValue"
)

NAVER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://m.stock.naver.com/",
    "Origin": "https://m.stock.naver.com",
}

PAGE_SIZE = 50
MAX_PAGES = 200
REQUEST_INTERVAL = 0.2

MARKET_MAPPING = {
    "KOSPI": "KOSPI",
    "STK": "KOSPI",
    "유가증권": "KOSPI",
    "유가증권시장": "KOSPI",
    "KOSDAQ": "KOSDAQ",
    "KSQ": "KOSDAQ",
    "코스닥": "KOSDAQ",
    "코스닥시장": "KOSDAQ",
}

EXCLUDED_KEYWORDS = (
    "ETF",
    "ETN",
    "ELW",
    "스팩",
    "SPAC",
    "인버스",
    "레버리지",
)

_session = requests.Session()
_session.headers.update(NAVER_HEADERS)


# ==========================================
# 종목코드 정규화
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
# 문자열 정규화
# ==========================================

def normalize_text(value):

    if value is None:
        return ""

    return re.sub(
        r"\s+",
        "",
        str(value).strip().upper(),
    )


# ==========================================
# 시장 정규화
# ==========================================

def normalize_market(value):

    value = normalize_text(value)

    return MARKET_MAPPING.get(value)


# ==========================================
# 일반주식 판별
# ==========================================

def is_common_stock(stock_type, name):

    name = normalize_text(name)
    stock_type = normalize_text(stock_type)

    if not name:
        return False

    for keyword in EXCLUDED_KEYWORDS:

        keyword = normalize_text(keyword)

        if keyword in name:
            return False

        if keyword in stock_type:
            return False

    # 우선주 제외
    if "우선주" in name:
        return False

    # 삼성전자우, 현대차2우B 등 제외
    if re.search(r"\d*우(?:B|C)?$", name):
        return False

    if re.search(r"우(?:B|C)$", name):
        return False

    if stock_type:

        excluded_types = (
            "ETF",
            "ETN",
            "ELW",
            "우선주",
            "스팩",
            "SPAC",
        )

        if any(
            keyword in stock_type
            for keyword in excluded_types
        ):
            return False

    return True


# ==========================================
# 종목 정규화
# ==========================================

def normalize_stock(row, market=None):

    if not isinstance(row, dict):
        return None

    code = normalize_code(
        row.get("code")
        or row.get("itemCode")
        or row.get("stockCode")
        or row.get("종목코드")
        or row.get("ISU_SRT_CD")
    )

    name = str(
        row.get("name")
        or row.get("stockName")
        or row.get("itemName")
        or row.get("stockNameKor")
        or row.get("종목명")
        or ""
    ).strip()

    market_value = (
        market
        or row.get("market")
        or row.get("marketType")
        or row.get("marketName")
        or row.get("시장구분")
    )

    normalized_market = normalize_market(
        market_value
    )

    stock_type = (
        row.get("stock_type")
        or row.get("stockType")
        or row.get("securityType")
        or row.get("종목구분")
        or ""
    )

    if not code or not name:
        return None

    if normalized_market not in MARKETS:
        return None

    if not is_common_stock(
        stock_type,
        name,
    ):
        return None

    return {
        "code": code,
        "name": name,
        "market": normalized_market,
        "stock_type": "COMMON",
    }


# ==========================================
# 중복 제거
# ==========================================

def deduplicate_stocks(rows):

    stocks = {}

    for row in rows:

        if not isinstance(row, dict):
            continue

        stock = normalize_stock(
            row,
            market=row.get("market"),
        )

        if stock:

            stocks.setdefault(
                stock["code"],
                stock,
            )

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
# 네이버 응답 파싱
# ==========================================

def extract_naver_stocks(payload):

    if not isinstance(payload, dict):

        raise ValueError(
            "네이버 응답 JSON 형식 오류"
        )

    rows = payload.get("stocks")

    if not isinstance(rows, list):

        raise ValueError(
            "네이버 응답에 stocks 배열이 없습니다. "
            f"응답 키: {list(payload.keys())}"
        )

    return rows


# ==========================================
# 네이버 시장별 종목 수집
# ==========================================

def fetch_naver_market(market):

    if market not in MARKETS:

        raise ValueError(
            f"지원하지 않는 시장: {market}"
        )

    all_stocks = {}

    last_error = None

    logger.info(
        "%s 네이버 종목 수집 시작",
        market,
    )

    for page in range(1, MAX_PAGES + 1):

        rows = None

        for attempt in range(REQUEST_RETRIES + 1):

            try:

                response = _session.get(
                    f"{NAVER_BASE_URL}/{market}",
                    params={
                        "page": page,
                        "pageSize": PAGE_SIZE,
                    },
                    timeout=REQUEST_TIMEOUT,
                )

                response.raise_for_status()

                payload = response.json()

                rows = extract_naver_stocks(
                    payload
                )

                break

            except Exception as error:

                last_error = error

                logger.warning(
                    "%s 요청 실패 | 페이지 %s | 시도 %s/%s | %s",
                    market,
                    page,
                    attempt + 1,
                    REQUEST_RETRIES + 1,
                    error,
                )

                if attempt < REQUEST_RETRIES:

                    time.sleep(
                        min(2 ** attempt, 10)
                    )

        if rows is None:

            raise RuntimeError(
                f"{market} {page}페이지 최종 실패: "
                f"{last_error}"
            )

        if not rows:

            logger.info(
                "%s 마지막 페이지: %s",
                market,
                page,
            )

            break

        accepted = 0

        for row in rows:

            stock = normalize_stock(
                row,
                market=market,
            )

            if stock:

                all_stocks[stock["code"]] = stock

                accepted += 1

        logger.info(
            "%s 페이지 %s | 원본 %s개 | 유효 %s개 | 누적 %s개",
            market,
            page,
            len(rows),
            accepted,
            len(all_stocks),
        )

        if len(rows) < PAGE_SIZE:
            break

        time.sleep(
            REQUEST_INTERVAL
        )

    else:

        raise RuntimeError(
            f"{market} 최대 페이지 초과: {MAX_PAGES}"
        )

    result = sorted(
        all_stocks.values(),
        key=lambda item: item["code"],
    )

    if not result:

        raise RuntimeError(
            f"{market} 네이버 종목 데이터가 없습니다."
        )

    logger.info(
        "%s 수집 완료: %s개",
        market,
        len(result),
    )

    return result


# ==========================================
# 전체 종목 수집
# ==========================================

def fetch_stock_universe():

    logger.info(
        "네이버 금융 전체 종목 수집 시작"
    )

    all_stocks = []

    for market in MARKETS:

        stocks = fetch_naver_market(
            market
        )

        all_stocks.extend(
            stocks
        )

    stocks = deduplicate_stocks(
        all_stocks
    )

    summary = market_summary(
        stocks
    )

    logger.info(
        "KOSPI 일반주식: %s개",
        summary.get("KOSPI", 0),
    )

    logger.info(
        "KOSDAQ 일반주식: %s개",
        summary.get("KOSDAQ", 0),
    )

    logger.info(
        "전체 일반주식: %s개",
        len(stocks),
    )

    for market in MARKETS:

        if summary.get(market, 0) == 0:

            raise RuntimeError(
                f"{market} 종목 목록이 비어 있습니다."
            )

    if len(stocks) < MIN_EXPECTED_STOCKS:

        raise RuntimeError(
            "종목 수가 최소 기준보다 적습니다. "
            f"현재 {len(stocks)}개 / "
            f"기준 {MIN_EXPECTED_STOCKS}개"
        )

    return stocks


# ==========================================
# JSON 원자적 저장
# ==========================================

def save_stock_universe(stocks):

    stocks = deduplicate_stocks(
        stocks
    )

    if len(stocks) < MIN_EXPECTED_STOCKS:

        raise ValueError(
            "저장할 종목 수가 부족합니다."
        )

    summary = market_summary(
        stocks
    )

    for market in MARKETS:

        if summary.get(market, 0) == 0:

            raise ValueError(
                f"{market} 종목 목록이 비어 있습니다."
            )

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    payload = {
        "updated_at": datetime.now(
            KST
        ).isoformat(),
        "total_count": len(stocks),
        "markets": summary,
        "source": "NAVER",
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

        temp_file.replace(
            STOCK_LIST_FILE
        )

    finally:

        if temp_file.exists():
            temp_file.unlink()

    clear_stock_cache()

    logger.info(
        "종목 목록 저장 완료: %s",
        STOCK_LIST_FILE,
    )

    return payload


# ==========================================
# 종목 목록 캐시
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

    rows = payload.get(
        "stocks",
        [],
    )

    if not isinstance(rows, list):

        raise ValueError(
            "종목 목록 배열 오류"
        )

    stocks = deduplicate_stocks(
        rows
    )

    if not stocks:

        raise ValueError(
            "유효한 종목이 없습니다."
        )

    summary = market_summary(
        stocks
    )

    for market in MARKETS:

        if summary.get(market, 0) == 0:

            raise ValueError(
                f"{market} 종목 데이터가 없습니다."
            )

    return tuple(
        dict(stock)
        for stock in stocks
    )


def clear_stock_cache():

    _load_stock_cache.cache_clear()


def load_stock_universe():

    return [
        dict(stock)
        for stock in _load_stock_cache()
    ]


def get_stock_universe():

    return load_stock_universe()


# ==========================================
# 시장별 종목 필터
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

    logger.info(
        "네이버 금융 종목 목록 갱신 시작"
    )

    # 전체 수집 성공 후에만 기존 파일 교체
    stocks = fetch_stock_universe()

    payload = save_stock_universe(
        stocks
    )

    logger.info(
        "종목 목록 갱신 성공: %s개",
        payload["total_count"],
    )

    logger.info(
        "시장별 결과: %s",
        payload["markets"],
    )

    return payload


# ==========================================
# 세션 종료
# ==========================================

def close_stock_session():

    _session.close()


# ==========================================
# 단독 실행
# ==========================================

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s "
            "[%(levelname)s] "
            "%(message)s"
        ),
    )

    try:

        payload = update_stock_universe()

        print("\n========== 종목 수집 결과 ==========")

        print(
            "출처:",
            payload["source"],
        )

        print(
            "전체:",
            payload["total_count"],
        )

        print(
            "KOSPI:",
            payload["markets"]["KOSPI"],
        )

        print(
            "KOSDAQ:",
            payload["markets"]["KOSDAQ"],
        )

        print(
            "갱신:",
            payload["updated_at"],
        )

        print("====================================")

    except Exception:

        logger.exception(
            "종목 목록 갱신 실패"
        )

        raise

    finally:

        close_stock_session()
