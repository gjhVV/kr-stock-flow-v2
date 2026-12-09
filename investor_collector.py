
import logging
import time

from datetime import datetime

from naver_client import (
    get_investor_data,
    parse_number,
)

from stock_universe import get_stock_universe

from storage import save_ranking

from utils import now_korea


logger = logging.getLogger(__name__)


INVESTORS = {
    "외국인": "외국인",
    "기관": "기관",
    "개인": "개인",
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


def collect_stock_investors(stock_info):

    code = stock_info["code"]

    trend_infos = get_investor_data(code)

    results = []

    for investor_name, api_name in INVESTORS.items():

        matched = [
            item for item in trend_infos
            if isinstance(item, dict)
            and str(
                item.get("investorCode")
                or item.get("investorName")
                or item.get("name")
                or ""
            ).strip() == api_name
        ]

        if not matched:
            continue

        row = matched[0]

        net_quantity = parse_number(
            find_value(row, QUANTITY_KEYS)
        )

        net_amount = parse_number(
            find_value(row, AMOUNT_KEYS)
        )

        if net_quantity is None:
            continue

        raw_date = find_value(row, DATE_KEYS)

        trade_date = None

        if raw_date:
            try:
                trade_date = str(raw_date)[:10]
                datetime.fromisoformat(trade_date)
            except ValueError:
                trade_date = None

        results.append({
            "code": code,
            "name": stock_info["name"],
            "market": stock_info["market"],
            "investor": investor_name,
            "net_quantity": net_quantity,
            "net_amount": net_amount,
            "rank": parse_number(row.get("rank")),
            "date": trade_date,
            "dates": [],
        })

    return results


def collect_all_investors(delay=0.25):

    universe = get_stock_universe()

    all_rows = []
    failed = []

    api_success_count = 0
    empty_count = 0

    total = len(universe)

    logger.info(
        "투자자 수급 수집 시작: %s개 종목",
        total,
    )

    for index, stock_info in enumerate(universe, start=1):

        try:

            rows = collect_stock_investors(stock_info)

            api_success_count += 1

            if rows:
                all_rows.extend(rows)
            else:
                empty_count += 1

        except Exception as error:

            failed.append({
                "code": stock_info["code"],
                "name": stock_info["name"],
                "error": str(error),
            })

            logger.warning(
                "[%s/%s] 수집 실패 %s: %s",
                index,
                total,
                stock_info["code"],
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
        raise RuntimeError("투자자 수급 데이터가 없습니다.")

    result = {
        "updated_at": now_korea().isoformat(
            timespec="seconds"
        ),
        "total_count": total,
        "api_success_count": api_success_count,
        "data_success_count": total - empty_count - len(failed),
        "empty_count": empty_count,
        "failed_count": len(failed),
        "failed": failed,
        "rows": all_rows,
    }

    save_ranking(all_rows)

    logger.info(
        "투자자 수급 저장 완료: %s행",
        len(all_rows),
    )

    return result


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    collect_all_investors()
