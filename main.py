
import logging
import sys

from investor_collector import collect_all_investors
from price_collector import collect_all_prices
from stock_universe import get_stock_universe, update_stock_universe
from storage import initialize_storage

logger = logging.getLogger(__name__)


def main(refresh_universe=False):

    logger.info("=" * 50)
    logger.info("국내 주식 데이터 수집 시작")
    logger.info("=" * 50)

    initialize_storage()

    if refresh_universe:
        update_stock_universe()

    universe = get_stock_universe()

    if not universe:
        raise RuntimeError("수집 대상 종목이 없습니다.")

    logger.info("수집 대상: %s개", len(universe))

    investor_result = collect_all_investors()

    if not investor_result.get("rows"):
        raise RuntimeError("수급 데이터 수집 실패")

    price_result = collect_all_prices()

    if not price_result.get("stocks"):
        raise RuntimeError("주가 데이터 수집 실패")

    logger.info("=" * 50)
    logger.info("전체 수집 결과")
    logger.info("종목: %s개", len(universe))
    logger.info("수급: %s행", len(investor_result["rows"]))
    logger.info(
        "수급 실패: %s개",
        investor_result["failed_count"],
    )
    logger.info(
        "주가 신규 성공: %s개",
        price_result["success_count"],
    )
    logger.info(
        "주가 실패: %s개",
        price_result["failed_count"],
    )
    logger.info("=" * 50)
    logger.info("수집 작업 완료")


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    try:
        refresh = "--refresh-universe" in sys.argv
        main(refresh_universe=refresh)

    except Exception:
        logger.exception("데이터 수집 작업 실패")
        sys.exit(1)
