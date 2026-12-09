
import logging
import time

from datetime import date, timedelta

from naver_client import (
    get_price_history,
    normalize_code,
)

from stock_universe import get_stock_universe

from storage import (
    load_prices,
    save_prices,
)

from utils import (
    today_korea,
    now_korea,
)


logger = logging.getLogger(__name__)


# ==========================================
# 개별 종목 주가 수집
# ==========================================

def collect_stock_price(stock_info):

    code = normalize_code(stock_info["code"])

    rows = get_price_history(code)

    today = today_korea()

    start_date = today - timedelta(days=45)

    history = {}

    for row in rows:

        if not isinstance(row, dict):
            continue

        traded_date = row.get("date")

        if not traded_date:
            continue

        try:

            parsed_date = date.fromisoformat(
                str(traded_date)[:10]
            )

        except (ValueError, TypeError):
            continue

        close = row.get("close")

        try:
            close = float(close)
        except (ValueError, TypeError):
            continue

        if close <= 0:
            continue

        if not start_date <= parsed_date <= today:
            continue

        key = parsed_date.isoformat()

        history[key] = {
            "date": key,
            "close": close,
        }

    result = sorted(
        history.values(),
        key=lambda item: item["date"],
    )

    if len(result) < 2:

        raise RuntimeError(
            f"유효한 주가 데이터 부족: {code}"
        )

    return {
        "code": code,
        "name": stock_info["name"],
        "market": stock_info["market"],
        "close": result[-1]["close"],
        "date": result[-1]["date"],
        "price_history": result,
    }


# ==========================================
# 전체 종목 주가 수집
# ==========================================

def collect_all_prices(delay=0.25):

    universe = get_stock_universe()

    if not universe:

        raise RuntimeError(
            "종목 목록이 없습니다."
        )

    previous = load_prices()

    previous_stocks = {}

    for item in previous.get("stocks", []):

        if not isinstance(item, dict):
            continue

        try:
            code = normalize_code(item.get("code"))
        except ValueError:
            continue

        previous_stocks[code] = item

    collected = {}

    failed = []

    success_count = 0

    total = len(universe)

    logger.info(
        "주가 수집 시작: %s개 종목",
        total,
    )

    for index, stock_info in enumerate(
        universe,
        start=1,
    ):

        code = normalize_code(
            stock_info["code"]
        )

        try:

            result = collect_stock_price(
                stock_info
            )

            collected[code] = result

            success_count += 1

        except Exception as error:

            failed.append({
                "code": code,
                "name": stock_info["name"],
                "error": str(error),
            })

            # 이전 정상 데이터 유지
            if code in previous_stocks:

                collected[code] = previous_stocks[code]

            logger.warning(
                "[%s/%s] 주가 수집 실패 %s: %s",
                index,
                total,
                code,
                error,
            )

        if index % 50 == 0 or index == total:

            logger.info(
                "진행률 %s/%s · 신규 성공 %s · 실패 %s · 보존 %s",
                index,
                total,
                success_count,
                len(failed),
                len(collected) - success_count,
            )

        if index < total:

            time.sleep(
                max(0, delay)
            )

    if not collected:

        raise RuntimeError(
            "수집된 주가 데이터가 없습니다."
        )

    result = {
        "updated_at": now_korea().isoformat(
            timespec="seconds"
        ),
        "total_count": total,
        "success_count": success_count,
        "preserved_count": len(collected) - success_count,
        "failed_count": len(failed),
        "failed": failed,
        "stocks": sorted(
            collected.values(),
            key=lambda item: item["code"],
        ),
    }

    save_prices(result)

    logger.info(
        "주가 데이터 저장 완료"
    )

    logger.info(
        "신규 수집 성공: %s",
        success_count,
    )

    logger.info(
        "기존 데이터 보존: %s",
        result["preserved_count"],
    )

    logger.info(
        "수집 실패: %s",
        len(failed),
    )

    return result


# ==========================================
# 직접 실행
# ==========================================

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:

        result = collect_all_prices()

        print("\n주가 수집 완료")

        print(
            "전체 종목:",
            result["total_count"],
        )

        print(
            "신규 성공:",
            result["success_count"],
        )

        print(
            "기존 데이터 보존:",
            result["preserved_count"],
        )

        print(
            "실패:",
            result["failed_count"],
        )

    except Exception:

        logger.exception(
            "전체 주가 수집 실패"
        )

        raise SystemExit(1)
