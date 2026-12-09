
import logging
import time

from naver_client import get_stock_integration
from stock_universe import get_stock_universe
from storage import save_ranking
from utils import now_korea, parse_number


logger = logging.getLogger(__name__)

INVESTORS = {
    "외국인": "외국인",
    "기관": "기관",
    "개인": "개인",
}


def find_value(data, keys):
    """여러 후보 키에서 값 찾기"""

    for key in keys:
        if key in data and data[key] is not None:
            return data[key]

    return None


def collect_stock_investors(stock_info):
    """개별 종목 투자자 수급 데이터"""

    code = stock_info["code"]

    response = get_stock_integration(code)

    trend_infos = response["dealTrendInfos"]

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
            ) == api_name
        ]

        if not matched:
            continue

        row = matched[0]

        net_quantity = parse_number(
            find_value(
                row,
                [
                    "netBuyQuantity",
                    "netBuyQty",
                    "netBuyVolume",
                    "netQuantity",
                ],
            )
        )

        net_amount = parse_number(
            find_value(
                row,
                [
                    "netBuyAmount",
                    "netAmount",
                    "netBuyValue",
                ],
            )
        )

        if net_quantity is None:
            continue

        results.append({
            "code": code,
            "name": stock_info["name"],
            "market": stock_info["market"],
            "investor": investor_name,
            "net_quantity": net_quantity,
            "net_amount": net_amount,
            "rank": parse_number(row.get("rank")),
            "dates": [],
        })

    return results


def collect_all_investors(delay=0.25):
    """전체 종목 투자자 수급 수집"""

    universe = get_stock_universe()

    all_rows = []
    failed = []

    total = len(universe)

    logger.info(
        "투자자 수급 수집 시작: %s개 종목",
        total,
    )

    for index, stock_info in enumerate(universe, start=1):

        try:
            rows = collect_stock_investors(stock_info)
            all_rows.extend(rows)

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

        time.sleep(delay)

    if not all_rows:
        raise RuntimeError(
            "투자자 수급 데이터가 없습니다."
        )

    result = {
        "updated_at": now_korea().isoformat(
            timespec="seconds"
        ),
        "total_count": total,
        "success_count": total - len(failed),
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

