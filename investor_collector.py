
import logging
import time

from datetime import datetime

from naver_client import get_investor_data
from utils import parse_number, parse_date, now_korea, normalize_code
from stock_universe import get_stock_universe
from storage import save_ranking

from config import INVESTORS

logger = logging.getLogger(__name__)

INVESTOR_NAMES = {
    "외국인": {"외국인", "FOREIGN"},
    "기관": {"기관", "기관계", "INSTITUTION"},
    "개인": {"개인", "INDIVIDUAL"},
}

QUANTITY_KEYS = [
    "netBuyQuantity",
    "netBuyQty",
    "netBuyVolume",
    "netQuantity",
]

AMOUNT_KEYS = [
    "netBuyAmount",
    "netAmount",
    "netBuyValue",
]

DATE_KEYS = [
    "date",
    "tradeDate",
    "localTradedAt",
    "businessDate",
]


def find_value(data, keys):

    if not isinstance(data, dict):
        return None

    for key in keys:

        value = data.get(key)

        if value is not None:
            return value

    return None


def match_investor(row):

    raw = str(
        row.get("investorCode")
        or row.get("investorName")
        or row.get("name")
        or ""
    ).strip().upper()

    for investor, aliases in INVESTOR_NAMES.items():

        if raw in aliases:
            return investor

    return None


def collect_stock_investors(stock_info):

    code = normalize_code(stock_info["code"])

    trend_infos = get_investor_data(code)

    results = []

    for row in trend_infos:

        if not isinstance(row, dict):
            continue

        investor = match_investor(row)

        if investor not in INVESTORS:
            continue

        quantity = parse_number(
            find_value(row, QUANTITY_KEYS)
        )

        amount = parse_number(
            find_value(row, AMOUNT_KEYS)
        )

        traded_date = parse_date(
            find_value(row, DATE_KEYS)
        )

        if quantity is None or amount is None or traded_date is None:
            continue

        results.append({
            "code": code,
            "name": stock_info["name"],
            "market": stock_info["market"],
            "investor": investor,
            "net_quantity": quantity,
            "net_amount": amount,
            "date": traded_date.isoformat(),
        })

    return results


def collect_all_investors(delay=None):

    universe = get_stock_universe()

    if delay is None:
        from config import REQUEST_DELAY
        delay = REQUEST_DELAY

    all_rows = []
    failed = []
    empty_count = 0

    total = len(universe)

    logger.info(
        "투자자 수급 수집 시작: %s개",
        total,
    )

    for index, stock in enumerate(universe, start=1):

        try:

            rows = collect_stock_investors(stock)

            if rows:
                all_rows.extend(rows)
            else:
                empty_count += 1

        except Exception as error:

            failed.append({
                "code": stock["code"],
                "name": stock["name"],
                "error": str(error),
            })

            logger.warning(
                "[%s/%s] %s 수집 실패: %s",
                index,
                total,
                stock["code"],
                error,
            )

        if index % 50 == 0 or index == total:

            logger.info(
                "진행률 %s/%s · 데이터 %s · 실패 %s",
                index,
                total,
                len(all_rows),
                len(failed),
            )

        if index < total:
            time.sleep(max(0, delay))

    if not all_rows:
        raise RuntimeError(
            "수급 데이터가 없습니다. 기존 데이터는 유지합니다."
        )

    payload = save_ranking(all_rows)

    result = {
        **payload,
        "api_success_count": total - len(failed),
        "data_success_count": total - empty_count - len(failed),
        "empty_count": empty_count,
        "failed_count": len(failed),
        "failed": failed,
    }

    logger.info(
        "수급 수집 완료: %s행",
        len(all_rows),
    )

    return result


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    collect_all_investors()
