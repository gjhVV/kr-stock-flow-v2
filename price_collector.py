
import logging
import time

from datetime import timedelta

from naver_client import get_stock_prices
from stock_universe import get_stock_universe
from storage import load_prices, save_prices
from utils import today_korea, now_korea, parse_number


logger = logging.getLogger(__name__)


def collect_stock_price(stock_info):
    """개별 종목의 주가 및 최근 1개월 이력 수집"""

    code = stock_info["code"]

    rows = get_stock_prices(code, page_size=60)

    today = today_korea()
    start_date = today - timedelta(days=45)

    history = {}

    for row in rows:
        if not isinstance(row, dict):
            continue

        traded_date = row.get("localTradedAt")

        if not traded_date:
            continue

        traded_date = str(traded_date)[:10]

        try:
            from datetime import date
            parsed_date = date.fromisoformat(traded_date)
        except ValueError:
            continue

        close = parse_number(row.get("closePrice"))

        if close is None or close <= 0:
            continue

        if not start_date <= parsed_date <= today:
            continue

        history[traded_date] = {
            "date": traded_date,
            "close": close,
        }

    result = sorted(
        history.values(),
        key=lambda item: item["date"],
    )

    if not result:
        raise RuntimeError(f"유효한 종가 없음: {code}")

    return {
        "code": code,
        "name": stock_info["name"],
        "market": stock_info["market"],
        "close": result[-1]["close"],
        "date": result[-1]["date"],
        "price_history": result,
    }


def collect_all_prices(delay=0.25):
    """전체 종목 주가 수집"""

    universe = get_stock_universe()

    previous = load_prices()
    previous_stocks = {
        item["code"]: item
        for item in previous.get("stocks", [])
        if isinstance(item, dict) and item.get("code")
    }

    collected = {}
    failed = []

    total = len(universe)

    logger.info("주가 수집 시작: %s개 종목", total)

    for index, stock_info in enumerate(universe, start=1):
        code = stock_info["code"]

        try:
            result = collect_stock_price(stock_info)
            collected[code] = result

        except Exception as error:
            failed.append({
                "code": code,
                "name": stock_info["name"],
                "error": str(error),
            })

            # 기존 정상 데이터가 있으면 보존
            if code in previous_stocks:
                collected[code] = previous_stocks[code]

            logger.warning(
                "[%s/%s] 실패 %s: %s",
                index,
                total,
                code,
                error,
            )

        if index % 50 == 0 or index == total:
            logger.info(
                "진행률 %s/%s · 성공 %s · 실패 %s",
                index,
                total,
                len(collected),
                len(failed),
            )

        time.sleep(delay)

    if not collected:
        raise RuntimeError("수집된 주가 데이터가 없습니다.")

    result = {
        "updated_at": now_korea().isoformat(timespec="seconds"),
        "total_count": total,
        "success_count": len(collected) - sum(
            1 for item in failed
            if item["code"] in previous_stocks
        ),
        "failed_count": len(failed),
        "failed": failed,
        "stocks": sorted(
            collected.values(),
            key=lambda item: item["code"],
        ),
    }

    save_prices(result)

    logger.info(
        "주가 저장 완료: %s개",
        len(result["stocks"]),
    )

    return result


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    collect_all_prices()

