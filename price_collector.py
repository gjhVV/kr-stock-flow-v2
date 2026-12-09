
import logging
import time

from naver_client import get_price_history
from stock_universe import get_stock_universe
from storage import load_prices, save_prices
from utils import now_korea

from config import REQUEST_DELAY

logger = logging.getLogger(__name__)


def collect_stock_price(stock_info):

    code = stock_info["code"]

    history = get_price_history(code)

    return {
        "code": code,
        "name": stock_info["name"],
        "market": stock_info["market"],
        "latest": {
            "date": history[-1]["date"],
            "close": history[-1]["close"],
        },
        "price_history": history,
    }


def collect_all_prices(delay=REQUEST_DELAY):

    universe = get_stock_universe()

    previous = load_prices()

    previous_stocks = previous.get("stocks", {})

    collected = {}
    failed = []

    fresh_codes = set()

    total = len(universe)

    logger.info("주가 수집 시작: %s개", total)

    for index, stock in enumerate(universe, start=1):

        code = stock["code"]

        try:

            result = collect_stock_price(stock)

            collected[code] = result
            fresh_codes.add(code)

        except Exception as error:

            failed.append({
                "code": code,
                "name": stock["name"],
                "error": str(error),
            })

            old = previous_stocks.get(code)

            if isinstance(old, dict) and old.get("price_history"):
                collected[code] = old

            logger.warning(
                "[%s/%s] %s 수집 실패: %s",
                index,
                total,
                code,
                error,
            )

        if index % 50 == 0 or index == total:

            logger.info(
                "진행률 %s/%s · 신규 성공 %s · 실패 %s",
                index,
                total,
                len(fresh_codes),
                len(failed),
            )

        if index < total and delay > 0:
            time.sleep(delay)

    if not collected:
        raise RuntimeError(
            "주가 데이터가 없습니다. 기존 데이터를 유지합니다."
        )

    result = {
        "updated_at": now_korea().isoformat(timespec="seconds"),
        "total_count": total,
        "success_count": len(fresh_codes),
        "failed_count": len(failed),
        "failed": failed,
        "stocks": dict(
            sorted(collected.items())
        ),
    }

    save_prices(result)

    logger.info(
        "주가 저장 완료: 신규 %s개, 보존 포함 %s개",
        len(fresh_codes),
        len(collected),
    )

    return result


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    collect_all_prices()
