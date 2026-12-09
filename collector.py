
import json
import time
import logging

from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import (
    DATA_DIR,
    RANKING_FILE,
    PRICE_FILE,
    KST,
    REQUEST_DELAY,
)

from stock_universe import get_stock_list
from naver_client import (
    get_investor_data,
    get_monthly_price_data,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(__name__)

INVESTORS = ("외국인", "기관", "개인")

MAX_WORKERS = 3


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    temp_path = path.with_suffix(".tmp")

    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )

    temp_path.replace(path)


def parse_number(value):
    if value is None:
        return None

    try:
        return float(str(value).replace(",", ""))
    except (ValueError, TypeError):
        return None


def collect_one_stock(stock):
    code = stock["code"]

    result = {
        "code": code,
        "name": stock["name"],
        "market": stock["market"],
        "investor_data": {},
        "price_history": [],
        "error": None,
    }

    try:
        investor_response = get_investor_data(code)

        deal_infos = investor_response["dealTrendInfos"]

        for investor in INVESTORS:
            matching = [
                row for row in deal_infos
                if row.get("traderName") == investor
            ]

            if matching:
                result["investor_data"][investor] = matching

        result["price_history"] = get_monthly_price_data(code)

    except Exception as error:
        result["error"] = str(error)

        logger.warning(
            "%s %s 수집 실패: %s",
            code,
            stock["name"],
            error,
        )

    return result


def build_ranking(results):
    rows = []

    for stock in results:
        if stock["error"]:
            continue

        for investor, records in stock["investor_data"].items():
            for rank, record in enumerate(records, start=1):
                rows.append({
                    "code": stock["code"],
                    "name": stock["name"],
                    "market": stock["market"],
                    "investor": investor,
                    "rank": rank,
                    "net_quantity": parse_number(
                        record.get("netBuyVolume")
                    ),
                    "net_amount": parse_number(
                        record.get("netBuyValue")
                    ),
                    "close": None,
                    "change": None,
                    "change_rate": None,
                    "dates": [],
                    "price_history": stock["price_history"],
                })

    return rows


def build_prices(results, updated_at):
    stocks = []

    for stock in results:
        history = stock["price_history"]

        if not history:
            continue

        latest = history[-1]
        previous = history[-2] if len(history) >= 2 else None

        price = latest["close"]
        previous_close = previous["close"] if previous else None

        change = (
            price - previous_close
            if previous_close is not None
            else None
        )

        change_rate = (
            change / previous_close * 100
            if previous_close
            else None
        )

        stocks.append({
            "code": stock["code"],
            "name": stock["name"],
            "price": price,
            "previous_close": previous_close,
            "change": change,
            "change_rate": change_rate,
            "fetched_at": updated_at,
        })

    return {
        "updated_at": updated_at,
        "stocks": stocks,
    }


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    logger.info("국내 종목 목록 수집 시작")

    universe = get_stock_list()

    logger.info(
        "수집 대상: %s개 종목",
        len(universe),
    )

    results = []

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(collect_one_stock, stock): stock
            for stock in universe
        }

        for future in as_completed(futures):
            stock = futures[future]

            try:
                results.append(future.result())
            except Exception:
                logger.exception(
                    "%s 수집 처리 오류",
                    stock["code"],
                )

            time.sleep(REQUEST_DELAY)

    updated_at = datetime.now(KST).isoformat()

    ranking = build_ranking(results)
    prices = build_prices(results, updated_at)

    save_json(RANKING_FILE, ranking)
    save_json(PRICE_FILE, prices)

    success = sum(
        1 for stock in results
        if not stock["error"]
    )

    logger.info("수집 완료")
    logger.info("전체: %s", len(universe))
    logger.info("성공: %s", success)
    logger.info("실패: %s", len(universe) - success)
    logger.info("랭킹 행: %s", len(ranking))
    logger.info("주가 종목: %s", len(prices["stocks"]))


if __name__ == "__main__":
    main()

