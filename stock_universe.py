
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

KRX_BASE_URL = (
    "https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd"
)

KRX_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/javascript, */*",
    "Origin": "https://data.krx.co.kr",
    "Referer": (
        "https://data.krx.co.kr/contents/MDC/MDI/"
        "mdiLoader/index.cmd?menuId=MDC0201020201"
    ),
    "Content-Type": "application/x-www-form-urlencoded",
}

KRX_PARAMS = {
    "bld": "dbms/MDC/STAT/standard/MDCSTAT01901",
    "locale": "ko_KR",
    "mktId": "ALL",
    "share": "1",
    "csvxls_isNo": "false",
}

# 일반주식 유형
COMMON_TYPES = {
    "COMMON",
    "일반주식",
    "보통주",
}

# 제외할 유형
EXCLUDED_TYPES = (
    "ETF",
    "ETN",
    "ELW",
    "우선주",
    "신주인수권",
    "수익증권",
    "스팩",
    "SPAC",
)

# 시장명 변환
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


# ==========================================
# 값 추출
# ==========================================

def get_value(row, keys):

    for key in keys:

        value = row.get(key)

        if value is not None and str(value).strip():

            return value

    return None


def normalize_text(value):

    if value is None:
        return ""

    return re.sub(
        r"\s+",
        "",
        str(value).strip().upper(),
    )


# ==========================================
# 종목코드 정규화
# ==========================================

def normalize_code(value):

    if value is None:
        return None

    code = str(value).strip()

    if re.fullmatch(r"\d+\.0", code):
        code = code[:-2]

    if not re.fullmatch(r"\d{1,6}", code):
        return None

    code = code.zfill(6)

    if code == "000000":
        return None

    return code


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

    stock_type = normalize_text(stock_type)
    name = normalize_text(name)

    # 명백한 제외 대상
    for keyword in EXCLUDED_TYPES:

        if normalize_text(keyword) in stock_type:
            return False

        if normalize_text(keyword) in name:
            return False

    # 우선주 추가 제외
    if "우선주" in name:
        return False

    if re.search(r"\d+우(B|C)?$", name):
        return False

    if re.search(r"우(B|C)$", name):
        return False

    # 일반주식 유형 확인
    if stock_type:

        if stock_type in {
            normalize_text(value)
            for value in COMMON_TYPES
        }:
            return True

        # KRX의 증권구분이 주권으로 반환되는 경우
        if stock_type == "주권":
            return True

        return False

    # 유형이 비어 있으면 share=1 조건을 참고하되
    # 명확한 제외 대상은 위에서 이미 제거한다.
    logger.debug(
        "증권 유형 미확인: %s",
        name,
    )

    return True


# ==========================================
# 종목 정규화
# ==========================================

def normalize_stock(row):

    if not isinstance(row, dict):
        return None

    code = normalize_code(
        get_value(
            row,
            (
                "code",
                "종목코드",
                "ISU_SRT_CD",
                "isuSrtCd",
                "shortCode",
            ),
        )
    )

    name = str(
        get_value(
            row,
            (
                "name",
                "종목명",
                "ISU_ABBRV",
                "isuAbbrv",
                "ISU_NM",
            ),
        ) or ""
    ).strip()

    market_value = get_value(
        row,
        (
            "market",
            "시장구분",
            "MKT_NM",
            "mktNm",
            "MKT_TP_NM",
        ),
    )

    market = normalize_market(
        market_value
    )

    stock_type = get_value(
        row,
        (
            "stock_type",
            "KIND_STKCERT_TP_NM",
            "kindStkcertTpNm",
            "종목구분",
            "SECUGRP_NM",
            "secugrpNm",
        ),
    )

    if not code or not name:
        return None

    if market not in MARKETS:
        return None

    if not is_common_stock(
        stock_type,
        name,
    ):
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
# KRX 응답 검사
# ==========================================

def extract_krx_rows(payload):

    if not isinstance(payload, dict):

        raise ValueError(
            "KRX 응답 JSON 형식 오류"
        )

    rows = payload.get(
        "OutBlock_1"
    )

    if isinstance(rows, list):
        return rows

    logger.error(
        "KRX 응답 키: %s",
        list(payload.keys()),
    )

    raise ValueError(
        "OutBlock_1 종목 목록을 찾을 수 없습니다."
    )


# ==========================================
# KRX 전체 종목 요청
# ==========================================

def fetch_krx_all():

    last_error = None

    for attempt in range(
        REQUEST_RETRIES + 1
    ):

        try:

            logger.info(
                "KRX 전체 종목 요청 %s/%s",
                attempt + 1,
                REQUEST_RETRIES + 1,
            )

            response = requests.post(
                KRX_BASE_URL,
                headers=KRX_HEADERS,
                data=KRX_PARAMS,
                timeout=REQUEST_TIMEOUT,
            )

            # HTTP 오류 응답 내용도 기록
            if response.status_code != 200:

                logger.error(
                    "KRX HTTP 오류: %s",
                    response.status_code,
                )

                logger.error(
                    "KRX 응답 내용: %s",
                    response.text[:1500],
                )

                response.raise_for_status()

            payload = response.json()

            rows = extract_krx_rows(
                payload
            )

            logger.info(
                "KRX 전체 원본 종목 수: %s",
                len(rows),
            )

            if rows:

                logger.info(
                    "KRX 응답 필드: %s",
                    list(rows[0].keys()),
                )

                logger.info(
                    "KRX 응답 샘플: %s",
                    str(rows[0])[:1000],
                )

            return rows

        except Exception as error:

            last_error = error

            logger.exception(
                "KRX 전체 종목 요청 실패"
            )

            # HTTP 400은 파라미터 오류일 가능성이 높으므로
            # 동일 요청을 반복하지 않는다.
            if (
                isinstance(error, requests.HTTPError)
                and error.response is not None
                and error.response.status_code == 400
            ):
                break

            if attempt < REQUEST_RETRIES:

                time.sleep(
                    min(2 ** attempt, 10)
                )

    raise RuntimeError(
        f"KRX 전체 종목 요청 최종 실패: {last_error}"
    )


# ==========================================
# 시장별 종목 수집
# ==========================================

def fetch_krx_market(market):

    if market not in MARKETS:

        raise ValueError(
            f"지원하지 않는 시장: {market}"
        )

    rows = fetch_krx_all()

    result = []

    for row in rows:

        if not isinstance(row, dict):
            continue

        stock = normalize_stock(row)

        if stock and stock["market"] == market:

            result.append(stock)

    result = deduplicate_stocks(
        result
    )

    if not result:

        raise RuntimeError(
            f"{market} 종목 데이터가 없습니다. "
            "KRX 응답 필드와 시장명을 확인하세요."
        )

    return result


# ==========================================
# 전체 종목 수집
# ==========================================

def fetch_stock_universe():

    # KRX 전체 시장을 한 번만 요청
    rows = fetch_krx_all()

    all_stocks = []

    rejected_count = 0

    unknown_market_count = 0

    for row in rows:

        if not isinstance(row, dict):

            rejected_count += 1
            continue

        market_value = get_value(
            row,
            (
                "MKT_NM",
                "mktNm",
                "MKT_TP_NM",
                "market",
                "시장구분",
            ),
        )

        if normalize_market(market_value) is None:

            unknown_market_count += 1

        stock = normalize_stock(row)

        if stock:

            all_stocks.append(stock)

        else:

            rejected_count += 1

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
        "제외 종목: %s개",
        rejected_count,
    )

    logger.info(
        "시장 구분 불명: %s개",
        unknown_market_count,
    )

    logger.info(
        "전체 일반주식: %s개",
        len(stocks),
    )

    for market in MARKETS:

        if summary.get(market, 0) == 0:

            raise RuntimeError(
                f"{market} 종목이 없습니다. "
                "KRX 시장명 필드를 확인하세요."
            )

    if len(stocks) < MIN_EXPECTED_STOCKS:

        raise RuntimeError(
            "종목 수가 최소 기준보다 적습니다. "
            f"현재 {len(stocks)}개 / "
            f"기준 {MIN_EXPECTED_STOCKS}개"
        )

    return stocks


# ==========================================
# JSON 저장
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
# 시장별 필터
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
        "KRX 종목 목록 갱신 시작"
    )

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

        print("\n========== 수집 결과 ==========")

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

        print("==============================")

    except Exception:

        logger.exception(
            "종목 목록 갱신 실패"
        )

        raise
