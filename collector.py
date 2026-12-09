
import json
import logging
import threading
import time

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from config import (
    KST,
    DATA_DIR,
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    INVESTORS,
    REQUEST_DELAY,
)

from stock_universe import load_stock_universe

from naver_client import (
    get_investor_data,
    get_price_history,
    parse_number,
    close_session,
)


# ==========================================
# 설정
# ==========================================

MAX_WORKERS = 2

MAX_STOCK_RETRIES = 1

MIN_SUCCESS_RATIO = 0.50

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

# 모든 작업 스레드에 공통 적용되는 요청 간격 제어
_request_lock = threading.Lock()
_last_request_time = 0.0


# ==========================================
# API 요청 속도 제어
# ==========================================

def wait_request_interval():

    global _last_request_time

    with _request_lock:

        now = time.monotonic()

        wait = (
            REQUEST_DELAY
            - (now - _last_request_time)
        )

        if wait > 0:
            time.sleep(wait)

        _last_request_time = time.monotonic()


# ==========================================
# JSON 로딩
# ==========================================

def load_json(path):

    path = Path(path)

    if not path.exists():
        return {}

    try:

        with path.open(
            "r",
            encoding="utf-8",
        ) as file:

            data = json.load(file)

        return data if isinstance(data, dict) else {}

    except (OSError, json.JSONDecodeError) as error:

        logger.error(
            "기존 데이터 읽기 실패: %s - %s",
            path,
            error,
        )

        raise RuntimeError(
            f"기존 데이터 손상 가능성: {path}"
        ) from error


# ==========================================
# 원자적 JSON 저장
# ==========================================

def save_json_atomic(path, data):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temp_path = path.with_suffix(
        path.suffix + ".tmp"
    )

    try:

        with temp_path.open(
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                data,
                file,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )

            file.flush()

        temp_path.replace(path)

    finally:

        if temp_path.exists():
            temp_path.unlink()


# ==========================================
# 투자자 이름 정규화
# ==========================================

INVESTOR_MAPPING = {
    "FOREIGN": "외국인",
    "INSTITUTION": "기관",
    "INDIVIDUAL": "개인",
    "외국인": "외국인",
    "기관": "기관",
    "개인": "개인",
}


def normalize_investor(value):

    if value is None:
        return None

    value = str(value).strip()

    return INVESTOR_MAPPING.get(
        value.upper(),
        INVESTOR_MAPPING.get(value),
    )


# ==========================================
# 투자자 데이터 변환
# ==========================================

def collect_investor_rows(stock, trend):

    rows = []

    if not isinstance(trend, list):
        raise ValueError("투자자 데이터 배열 오류")

    for item in trend:

        if not isinstance(item, dict):
            continue

        investor = (
            item.get("investorCode")
            or item.get("investorName")
            or item.get("investor")
        )

        investor_name = normalize_investor(
            investor
        )

        if investor_name not in INVESTORS:
            continue

        quantity = parse_number(
            item.get("netVolume")
            if item.get("netVolume") is not None
            else item.get("netQuantity")
            if item.get("netQuantity") is not None
            else item.get("net_quantity")
        )

        amount = parse_number(
            item.get("netAmount")
            if item.get("netAmount") is not None
            else item.get("net_amount")
        )

        traded_date = (
            item.get("localTradedAt")
            or item.get("date")
        )

        if quantity is None or amount is None:
            continue

        if not traded_date:
            continue

        rows.append({
            "code": stock["code"],
            "name": stock["name"],
            "market": stock["market"],
            "investor": investor_name,
            "net_quantity": quantity,
            "net_amount": amount,
            "date": str(traded_date)[:10],
        })

    return rows


# ==========================================
# 기존 데이터 인덱스
# ==========================================

def index_old_ranking(payload):

    stocks = payload.get("stocks", [])

    if not isinstance(stocks, list):
        return {}

    result = {}

    for row in stocks:

        if not isinstance(row, dict):
            continue

        code = str(row.get("code", ""))

        if code:
            result.setdefault(code, []).append(row)

    return result


def index_old_prices(payload):

    stocks = payload.get("stocks", {})

    if not isinstance(stocks, dict):
        return {}

    return stocks


# ==========================================
# 종목별 데이터 수집
# ==========================================

def collect_one_stock(stock):

    code = stock["code"]

    investor_rows = None
    price_result = None

    investor_error = None
    price_error = None

    # 투자자 데이터 독립 수집
    for attempt in range(MAX_STOCK_RETRIES + 1):

        try:

            wait_request_interval()

            trend = get_investor_data(code)

            investor_rows = collect_investor_rows(
                stock,
                trend,
            )

            if not investor_rows:
                raise ValueError(
                    "유효한 투자자 데이터가 없습니다."
                )

            break

        except Exception as error:

            investor_error = error

            if attempt < MAX_STOCK_RETRIES:
                time.sleep(1)

    # 주가 데이터 독립 수집
    for attempt in range(MAX_STOCK_RETRIES + 1):

        try:

            wait_request_interval()

            history = get_price_history(code)

            if not history:
                raise ValueError(
                    "유효한 주가 데이터가 없습니다."
                )

            price_result = {
                "code": code,
                "name": stock["name"],
                "market": stock["market"],
                "price_history": history,
                "latest": history[-1],
            }

            break

        except Exception as error:

            price_error = error

            if attempt < MAX_STOCK_RETRIES:
                time.sleep(1)

    success = (
        investor_rows is not None
        or price_result is not None
    )

    return {
        "code": code,
        "name": stock["name"],
        "investor_rows": investor_rows,
        "price": price_result,
        "investor_error": investor_error,
        "price_error": price_error,
        "success": success,
    }


# ==========================================
# 데이터 병합
# ==========================================

def merge_ranking(old_payload, new_results):

    old_index = index_old_ranking(
        old_payload
    )

    result = {}

    for item in new_results:

        code = item["code"]

        if item["investor_rows"] is not None:

            # 정상 갱신된 종목은 과거 해당 종목 데이터 교체
            result[code] = item["investor_rows"]

        else:

            # 수집 실패 종목은 기존 데이터 유지
            if code in old_index:
                result[code] = old_index[code]

    rows = []

    seen = set()

    for code in sorted(result):

        for row in result[code]:

            key = (
                row.get("code"),
                row.get("investor"),
                row.get("date"),
            )

            if key in seen:
                continue

            seen.add(key)
            rows.append(row)

    return rows


def merge_prices(old_payload, new_results):

    old_prices = index_old_prices(
        old_payload
    )

    result = dict(old_prices)

    for item in new_results:

        code = item["code"]

        if item["price"] is not None:

            result[code] = item["price"]

        # 실패하면 기존 가격 데이터 유지

    return result


# ==========================================
# 전체 종목 수집
# ==========================================

def collect_all_stocks():

    stocks = load_stock_universe()

    if not stocks:
        raise RuntimeError(
            "수집 대상 종목이 없습니다."
        )

    old_ranking = load_json(
        RANKING_FILE
    )

    old_prices = load_json(
        PRICE_HISTORY_FILE
    )

    logger.info(
        "전체 수집 시작: %s개 종목 / 동시 작업 %s개",
        len(stocks),
        MAX_WORKERS,
    )

    results = []

    success_count = 0
    failure_count = 0

    start_time = time.monotonic()

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(
                collect_one_stock,
                stock,
            ): stock
            for stock in stocks
        }

        for index, future in enumerate(
            as_completed(futures),
            start=1,
        ):

            stock = futures[future]

            try:

                item = future.result()

                results.append(item)

                if item["success"]:
                    success_count += 1
                else:
                    failure_count += 1

                logger.info(
                    "[%s/%s] %s %s | 수급:%s 주가:%s",
                    index,
                    len(stocks),
                    stock["code"],
                    stock["name"],
                    "성공" if item["investor_rows"] is not None else "실패",
                    "성공" if item["price"] is not None else "실패",
                )

            except Exception:

                failure_count += 1

                logger.exception(
                    "%s 작업 오류",
                    stock["code"],
                )

    elapsed = time.monotonic() - start_time

    ratio = (
        success_count / len(stocks)
        if stocks else 0
    )

    logger.info(
        "수집 완료 | 성공 %s | 실패 %s | 소요 %.1f초",
        success_count,
        failure_count,
        elapsed,
    )

    if ratio < MIN_SUCCESS_RATIO:

        raise RuntimeError(
            "전체 성공률이 기준보다 낮습니다. "
            "기존 데이터 저장을 중단합니다."
        )

    ranking_rows = merge_ranking(
        old_ranking,
        results,
    )

    price_data = merge_prices(
        old_prices,
        results,
    )

    fresh_ranking_count = sum(
        item["investor_rows"] is not None
        for item in results
    )

    fresh_price_count = sum(
        item["price"] is not None
        for item in results
    )

    if fresh_ranking_count == 0:

        raise RuntimeError(
            "신규 투자자 데이터가 없습니다."
        )

    if not ranking_rows:

        raise RuntimeError(
            "저장할 투자자 데이터가 없습니다."
        )

    return {
        "ranking": ranking_rows,
        "prices": price_data,
        "success_count": success_count,
        "failure_count": failure_count,
        "total_count": len(stocks),
        "investor_success_count": fresh_ranking_count,
        "price_success_count": fresh_price_count,
        "elapsed_seconds": round(elapsed, 2),
    }


# ==========================================
# 결과 저장
# ==========================================

def save_collection_result(result):

    updated_at = datetime.now(
        KST
    ).isoformat()

    ranking_payload = {
        "updated_at": updated_at,
        "total_count": result["total_count"],
        "success_count": result["success_count"],
        "failure_count": result["failure_count"],
        "investor_success_count": result[
            "investor_success_count"
        ],
        "stocks": result["ranking"],
    }

    price_payload = {
        "updated_at": updated_at,
        "total_count": len(result["prices"]),
        "success_count": result["price_success_count"],
        "stocks": result["prices"],
    }

    # 두 파일을 먼저 준비한 뒤 교체
    ranking_temp = RANKING_FILE.with_suffix(
        ".json.tmp"
    )

    price_temp = PRICE_HISTORY_FILE.with_suffix(
        ".json.tmp"
    )

    try:

        for path, payload in (
            (ranking_temp, ranking_payload),
            (price_temp, price_payload),
        ):

            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with path.open(
                "w",
                encoding="utf-8",
            ) as file:

                json.dump(
                    payload,
                    file,
                    ensure_ascii=False,
                    allow_nan=False,
                    separators=(",", ":"),
                )

                file.flush()

        ranking_temp.replace(RANKING_FILE)

        price_temp.replace(PRICE_HISTORY_FILE)

    finally:

        for path in (
            ranking_temp,
            price_temp,
        ):

            if path.exists():
                path.unlink()

    logger.info(
        "데이터 저장 완료"
    )


# ==========================================
# 메인 실행
# ==========================================

def main():

    start = time.monotonic()

    logger.info(
        "국내 주식 데이터 수집 시작"
    )

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    try:

        result = collect_all_stocks()

        save_collection_result(
            result
        )

        logger.info(
            "전체 작업 완료 | 수급 성공 %s | 주가 성공 %s | 소요 %.1f초",
            result["investor_success_count"],
            result["price_success_count"],
            time.monotonic() - start,
        )

    finally:

        close_session()


if __name__ == "__main__":
    main()
