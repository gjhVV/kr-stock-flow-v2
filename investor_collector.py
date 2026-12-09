
import logging
import time

from datetime import date, datetime

from config import INVESTORS

from naver_client import (
    get_investor_data,
    parse_number,
)

from stock_universe import get_stock_universe

from storage import save_ranking

from utils import now_korea


logger = logging.getLogger(__name__)


# ==========================================
# 투자자 설정
# ==========================================

INVESTOR_ALIASES = {
    "외국인": ["외국인", "외국인투자자"],
    "기관": ["기관", "기관합계", "기관계"],
    "개인": ["개인", "개인투자자"],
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


# ==========================================
# 공통 값 검색
# ==========================================

def find_value(data, keys):

    if not isinstance(data, dict):
        return None

    for key in keys:

        value = data.get(key)

        if value is not None:
            return value

    return None


# ==========================================
# 거래일 변환
# ==========================================

def normalize_trade_date(value):

    if value is None:
        return None

    try:

        result = date.fromisoformat(
            str(value).strip()[:10]
        )

        return result.isoformat()

    except (ValueError, TypeError):

        return None


# ==========================================
# 투자자 이름 확인
# ==========================================

def normalize_investor(row):

    if not isinstance(row, dict):
        return None

    for key in (
        "investorCode",
        "investorName",
        "name",
    ):

        value = row.get(key)

        if value is None:
            continue

        value = str(value).strip()

        for investor, aliases in INVESTOR_ALIASES.items():

            if value in aliases:
                return investor

    return None


# ==========================================
# 개별 종목 수급 수집
# ==========================================

def collect_stock_investors(stock_info):

    code = str(stock_info["code"]).zfill(6)

    trend_infos = get_investor_data(code)

    if not isinstance(trend_infos, list):

        raise ValueError(
            f"투자자 데이터 형식 오류: {code}"
        )

    results = []

    for investor_name in INVESTORS:

        matched = [
            item
            for item in trend_infos
            if normalize_investor(item) == investor_name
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

        # 필수 수량이 없으면 저장하지 않음
        if net_quantity is None:
            continue

        # 금액이 없는 데이터는 별도 검증이 필요하므로 제외
        if net_amount is None:
            continue

        trade_date = normalize_trade_date(
            find_value(row, DATE_KEYS)
        )

        if trade_date is None:
            continue

        results.append({
            "code": code,
            "name": stock_info["name"],
            "market": stock_info["market"],
            "investor": investor_name,
            "net_quantity": net_quantity,
            "net_amount": net_amount,
            "rank": parse_number(
                row.get("rank")
            ),
            "date": trade_date,
        })

    return results


# ==========================================
# 전체 종목 수급 수집
# ==========================================

def collect_all_investors(delay=0.25):

    universe = get_stock_universe()

    if not universe:

        raise RuntimeError(
            "종목 목록이 없습니다."
        )

    all_rows = []

    failed = []

    api_success_count = 0

    empty_count = 0

    total = len(universe)

    logger.info(
        "투자자 수급 수집 시작: %s개 종목",
        total,
    )

    for index, stock_info in enumerate(
        universe,
        start=1,
    ):

        try:

            rows = collect_stock_investors(
                stock_info
            )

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
                "진행률 %s/%s · 데이터 %s · API 성공 %s · 실패 %s",
                index,
                total,
                len(all_rows),
                api_success_count,
                len(failed),
            )

        if index < total:

            time.sleep(
                max(0, delay)
            )

    if not all_rows:

        raise RuntimeError(
            "투자자 수급 데이터가 없습니다."
        )

    # 동일 종목, 투자자, 거래일 중복 제거
    unique_rows = {}

    for row in all_rows:

        key = (
            row["code"],
            row["investor"],
            row["date"],
        )

        unique_rows[key] = row

    all_rows = list(
        unique_rows.values()
    )

    all_rows.sort(
        key=lambda row: (
            row["market"],
            row["investor"],
            -row["net_amount"],
        )
    )

    data_success_count = total - empty_count - len(failed)

    result = {
        "updated_at": now_korea().isoformat(
            timespec="seconds"
        ),
        "total_count": total,
        "api_success_count": api_success_count,
        "data_success_count": data_success_count,
        "empty_count": empty_count,
        "failed_count": len(failed),
        "failed": failed,
        "row_count": len(all_rows),
        "rows": all_rows,
    }

    # 기존 데이터 저장 형식과 호환
    save_ranking(all_rows)

    logger.info(
        "투자자 수급 수집 완료"
    )

    logger.info(
        "전체 종목: %s",
        total,
    )

    logger.info(
        "API 성공: %s",
        api_success_count,
    )

    logger.info(
        "데이터 확보: %s",
        data_success_count,
    )

    logger.info(
        "실패: %s",
        len(failed),
    )

    logger.info(
        "최종 저장: %s행",
        len(all_rows),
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

        result = collect_all_investors()

        print("\n수집 완료")

        print(
            "전체 종목:",
            result["total_count"],
        )

        print(
            "API 성공:",
            result["api_success_count"],
        )

        print(
            "데이터 확보:",
            result["data_success_count"],
        )

        print(
            "실패:",
            result["failed_count"],
        )

        print(
            "저장 행:",
            result["row_count"],
        )

    except Exception:

        logger.exception(
            "투자자 수급 수집 실패"
        )

        raise SystemExit(1)
