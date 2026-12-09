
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
        "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://data.krx.co.kr/",
    "Origin": "https://data.krx.co.kr",
    "Accept": "application/json, text/javascript, */*",
    "Content-Type": "application/x-www-form-urlencoded",
}

# 허용하는 일반주식 유형
COMMON_TYPE_KEYWORDS = {
    "COMMON",
    "일반주식",
    "보통주",
    "주권",
}

# 제외할 증권 유형
EXCLUDED_TYPE_KEYWORDS = {
    "ETF",
    "ETN",
    "ELW",
    "수익증권",
    "주식예탁증서",
    "신주인수권",
    "투자회사",
    "부동산투자회사",
    "선박투자회사",
    "사회간접자본투융자회사",
    "기업인수목적회사",
    "SPAC",
    "스팩",
}

# 종목명으로 추가 제외할 대상
EXCLUDED_NAME_KEYWORDS = (
    "ETF",
    "ETN",
    "ELW",
    "스팩",
    "기업인수목적",
)


# ==========================================
# 공통 유틸리티
# ==========================================

def get_value(row, keys):
    """여러 후보 필드에서 첫 번째 유효한 값 반환."""

    for key in keys:

        value = row.get(key)

        if value is not None and str(value).strip():

            return value

    return None


def normalize_text(value):
    """문자열 정규화."""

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
# 일반주식 판별
# ==========================================

def is_common_stock(stock_type, name):
    """
    KRX 증권 유형과 종목명을 이용한 일반주식 판별.

    유형 필드가 비어 있는 경우에는 종목명으로
    명백한 ETF/ETN/스팩 등을 제외한다.

    실제 KRX 응답 필드 검증이 필요하다.
    """

    stock_type = normalize_text(stock_type)

    name = normalize_text(name)

    # 명시적인 제외 유형
    for keyword in EXCLUDED_TYPE_KEYWORDS:

        if normalize_text(keyword) in stock_type:

            return False

    # 종목명 기준 제외
    for keyword in EXCLUDED_NAME_KEYWORDS:

        if normalize_text(keyword) in name:

            return False

    # 우선주 제외
    if "우선주" in name:

        return False

    if re.search(r"\d+우(B|C)?$", name):

        return False

    if re.search(r"우(B|C)$", name):

        return False

    # 유형이 확인되면 허용 유형인지 확인
    if stock_type:

        if stock_type in {
            normalize_text(value)
            for value in COMMON_TYPE_KEYWORDS
        }:

            return True

        # KRX에서 주권을 포함하는 상세 명칭 허용
        if "주권" in stock_type:

            return True

        # 유형이 명확하지 않으면 제외하지 않고
        # 원본 응답 검증을 위해 별도 로그를 남긴다.
        logger.debug(
            "확인되지 않은 증권 유형: %s / %s",
            name,
            stock_type,
        )

        return False

    # 유형 필드가 없는 경우:
    # KRX 주식목록 응답의 나머지 조건을 확인하여 사용
    logger.debug(
        "증권 유형 필드 없음: %s",
        name,
    )

    return True


# ==========================================
# 종목 데이터 정규화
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
                "ISU_CD",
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
                "korSecnNm",
                "ISU_NM",
            ),
        ) or ""
    ).strip()

    market = str(
        get_value(
            row,
            (
                "market",
                "시장구분",
                "MKT_NM",
                "mktNm",
            ),
        ) or ""
    ).strip().upper()

    stock_type = str(
        get_value(
            row,
            (
                "stock_type",
                "종목구분",
                "KIND_STKCERT_TP_NM",
                "kindStkcertTpNm",
                "SECUGRP_NM",
                "secugrpNm",
            ),
        ) or ""
    ).strip()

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
# 중복 종목 제거
# ==========================================

def deduplicate_stocks(rows):

    stocks = {}

    for row in rows:

        stock = normalize_stock(row)

        if stock is not None:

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
# 시장별 종목 통계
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
# KRX 응답 데이터 추출
# ==========================================

def extract_krx_rows(payload):

    if not isinstance(payload, dict):

        raise ValueError(
            "KRX 응답이 JSON 객체가 아닙니다."
        )

    possible_keys = (
        "OutBlock_1",
        "output",
        "data",
        "block1",
    )

    for key in possible_keys:

        rows = payload.get(key)

        if isinstance(rows, list):

            return rows

    logger.error(
        "KRX 응답 필드 확인 필요. 반환 키: %s",
        list(payload.keys()),
    )

    raise ValueError(
        "KRX 응답에서 종목 목록 배열을 찾을 수 없습니다."
    )


# ==========================================
# KRX 시장별 종목 수집
# ==========================================

def fetch_krx_market(market):

    if market not in MARKETS:

        raise ValueError(
            f"지원하지 않는 시장: {market}"
        )

    params = {
        "bld": "dbms/MDC/STAT/standard/MDCSTAT01901",
        "mktId": (
            "STK"
            if market == "KOSPI"
            else "KSQ"
        ),
        "share": "1",
        "csvxls_isNo": "false",
    }

    last_error = None

    for attempt in range(
        REQUEST_RETRIES + 1
    ):

        try:

            logger.info(
                "%s KRX 요청: %s/%s",
                market,
                attempt + 1,
                REQUEST_RETRIES + 1,
            )

            response = requests.post(
                KRX_BASE_URL,
                headers=KRX_HEADERS,
                data=params,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()

            try:

                payload = response.json()

            except ValueError as error:

                logger.error(
                    "KRX JSON 변환 실패: %s",
                    response.text[:500],
                )

                raise ValueError(
                    "KRX 응답이 JSON 형식이 아닙니다."
                ) from error

            rows = extract_krx_rows(payload)

            logger.info(
                "%s KRX 원본 응답: %s개",
                market,
                len(rows),
            )

            if rows:

                logger.info(
                    "%s 응답 필드: %s",
                    market,
                    list(rows[0].keys()),
                )

                logger.info(
                    "%s 응답 샘플: %s",
                    market,
                    str(rows[0])[:500],
                )

            result = []

            rejected_count = 0

            missing_type_count = 0

            for row in rows:

                if not isinstance(row, dict):

                    rejected_count += 1

                    continue

                raw_type = get_value(
                    row,
                    (
                        "KIND_STKCERT_TP_NM",
                        "kindStkcertTpNm",
                        "SECUGRP_NM",
                        "secugrpNm",
                    ),
                )

                if raw_type is None:

                    missing_type_count += 1

                stock = normalize_stock({
                    "code": get_value(
                        row,
                        (
                            "ISU_SRT_CD",
                            "isuSrtCd",
                            "shortCode",
                        ),
                    ),
                    "name": get_value(
                        row,
                        (
                            "ISU_ABBRV",
                            "isuAbbrv",
                            "korSecnNm",
                        ),
                    ),
                    "market": market,
                    "stock_type": raw_type,
                })

                if stock:

                    result.append(stock)

                else:

                    rejected_count += 1

            result = deduplicate_stocks(
                result
            )

            logger.info(
                "%s 필터 결과 | 정상 %s | 제외 %s | 유형 필드 없음 %s",
                market,
                len(result),
                rejected_count,
                missing_type_count,
            )

            if not result:

                raise ValueError(
                    f"{market} 일반주식 데이터가 없습니다. "
                    f"원본 응답 {len(rows)}개 / "
                    f"제외 {rejected_count}개"
                )

            return result

        except Exception as error:

            last_error = error

            logger.exception(
                "%s 수집 실패 %s/%s",
                market,
                attempt + 1,
                REQUEST_RETRIES + 1,
            )

            if attempt < REQUEST_RETRIES:

                time.sleep(
                    min(2 ** attempt, 10)
                )

    raise RuntimeError(
        f"{market} 최종 수집 실패: {last_error}"
    )


# ==========================================
# 전체 시장 종목 수집
# ==========================================

def fetch_stock_universe():

    all_stocks = []

    market_results = {}

    for market in MARKETS:

        logger.info(
            "========== %s 수집 시작 ==========",
            market,
        )

        stocks = fetch_krx_market(
            market
        )

        market_results[market] = len(
            stocks
        )

        logger.info(
            "%s 수집 완료: %s개",
            market,
            len(stocks),
        )

        all_stocks.extend(
            stocks
        )

    stocks = deduplicate_stocks(
        all_stocks
    )

    if len(stocks) < MIN_EXPECTED_STOCKS:

        raise RuntimeError(
            "전체 종목 수가 최소 기준보다 적습니다. "
            f"현재 {len(stocks)}개 / "
            f"기준 {MIN_EXPECTED_STOCKS}개"
        )

    summary = market_summary(
        stocks
    )

    logger.info(
        "전체 종목 수집 완료: %s개",
        len(stocks),
    )

    logger.info(
        "시장별 종목 수: %s",
        summary,
    )

    return stocks


# ==========================================
# 종목 목록 저장
# ==========================================

def save_stock_universe(stocks):

    stocks = deduplicate_stocks(
        stocks
    )

    if len(stocks) < MIN_EXPECTED_STOCKS:

        raise ValueError(
            f"종목 수가 부족합니다: {len(stocks)}"
        )

    summary = market_summary(
        stocks
    )

    # 두 시장 모두 종목이 있는지 확인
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
        "종목 목록 파일 저장 완료: %s",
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

        payload = json.load(
            file
        )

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


# ==========================================
# 저장된 종목 목록 불러오기
# ==========================================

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
        "KRX 전체 종목 목록 갱신 시작"
    )

    stocks = fetch_stock_universe()

    payload = save_stock_universe(
        stocks
    )

    logger.info(
        "종목 목록 갱신 완료: %s개",
        payload["total_count"],
    )

    logger.info(
        "시장별 종목 수: %s",
        payload["markets"],
    )

    return payload


# ==========================================
# 단독 실행 테스트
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

        print("\n================================")
        print("KRX 종목 목록 수집 성공")
        print("================================")

        print(
            "전체 종목:",
            payload["total_count"],
        )

        print(
            "시장별:",
            payload["markets"],
        )

        print(
            "갱신 시간:",
            payload["updated_at"],
        )

        print("================================")

    except Exception:

        logger.exception(
            "KRX 종목 목록 수집 최종 실패"
        )

        raise
