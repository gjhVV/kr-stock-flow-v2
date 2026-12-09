
import logging
import sys

from investor_collector import collect_all_investors
from price_collector import collect_all_prices
from stock_universe import get_stock_universe


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
    ],
)

logger = logging.getLogger(__name__)


def main():
    logger.info("국내 주식 데이터 수집 시작")

    # 1. 종목 목록 확인
    universe = get_stock_universe()

    if not universe:
        raise RuntimeError("수집 대상 종목이 없습니다.")

    logger.info(
        "수집 대상: %s개 종목",
        len(universe),
    )

    # 2. 투자자 수급 데이터 수집
    logger.info("투자자 수급 수집 시작")

    investor_result = collect_all_investors()

    if not investor_result.get("rows"):
        raise RuntimeError("투자자 데이터 수집 실패")

    # 3. 주가 데이터 수집
    logger.info("주가 수집 시작")

    price_result = collect_all_prices()

    if not price_result.get("stocks"):
        raise RuntimeError("주가 데이터 수집 실패")

    # 4. 결과 요약
    logger.info("=" * 40)

    logger.info(
        "투자자 데이터: %s행",
        len(investor_result["rows"]),
    )

    logger.info(
        "투자자 수집 실패: %s개",
        investor_result["failed_count"],
    )

    logger.info(
        "주가 데이터: %s개",
        len(price_result["stocks"]),
    )

    logger.info(
        "주가 수집 실패: %s개",
        price_result["failed_count"],
    )

    logger.info("=" * 40)

    logger.info("전체 수집 작업 완료")


if __name__ == "__main__":
    try:
        main()

    except Exception:
        logger.exception("데이터 수집 작업 실패")
        sys.exit(1)

