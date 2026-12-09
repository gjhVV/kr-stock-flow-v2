
import logging
import time

from config import INVESTORS, REQUEST_DELAY
from naver_client import get_investor_data
from stock_universe import get_stock_universe
from storage import save_ranking
from utils import (
    now_korea,
    parse_number,
    parse_date,
    normalize_code,
)


logger = logging.getLogger(__name__)


# ==========================================
# NAVER API 필드
# ==========================================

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
# 공통 데이터 처리
# ==========================================

def find_value(data, keys):
    """여러 후보 필드에서 첫 번째 유효 값을 찾는다."""

    if not isinstance(data, dict):
        return None

    for key in keys:

        value = data.get(key)

        if value is not None and value != "":
            return value

    return None


def normalize_investor_name(row):
    """NAVER 응답에서 투자자 이름을 추출한다."""

    if not isinstance(row, dict):
        return None

    value = (
        row.get("investorCode")
        or row.get("investorName")
        or row.get("name")
    )

    if value is None:
        return None

    return str(value).strip()


# ==========================================
# 개별 종목 수급 수집
# ==========================================

def collect_stock_investors(stock_info):
    """개별 종목의 투자자별 순매수 데이터 수집"""

    code = normalize_code(stock_info.get("code"))

    if not code:
        raise ValueError("잘못된 종목 코드")

    name = str(stock_info.get("name", "")).strip()
    market = stock_info.get("market")

    if not name:
        raise ValueError(f"종목명 누락: {code}")

    if not market:
        raise ValueError(f"시장 정보 누락: {code}")

    trend_infos = get_investor_data(code)

    if not isinstance(trend_infos, list):
        raise ValueError(
            f"투자자 API 응답 형식 오류: {code}"
        )

    results = []

    today = now_korea().date()

    for investor in INVESTORS:

        matched = [
            item
            for item in trend_infos
            if isinstance(item, dict)
            and normalize_investor_name(item) == investor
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

        if net_amount is None:
            continue

        traded_date = parse_date(
            find_value(row, DATE_KEYS)
        )

        if traded_date is None:
            continue

        if traded_date > today:
            continue

        results.append({
            "code": code,
            "name": name,
            "market": market,
            "investor": investor,
            "net_quantity": net_quantity,
            "net_amount": net_amount,
            "rank": parse_number(row.get("rank")),
            "date": traded_date.isoformat(),
        })

    return results


# ==========================================
# 중복 제거
# ==========================================

def deduplicate_rows(rows):
    """종목·투자자·거래일 기준 중복 제거"""

    unique = {}

    for row in rows:

        key = (
            row["code"],
            row["investor"],
            row["date"],
        )

        unique[key] = row

    return sorted(
        unique.values(),
        key=lambda item: (
            item["code"],
            item["investor"],
            item["date"],
        ),
    )


# ==========================================
# 전체 종목 수급 수집
# ==========================================

def collect_all_investors(delay=REQUEST_DELAY):
    """전체 종목 투자자별 수급 데이터 수집"""

    universe = get_stock_universe()

    if not universe:
        raise RuntimeError(
            "수집 대상 종목이 없습니다."
        )

    all_rows = []
    failed = []

    empty_count = 0
    success_count = 0

    total = len(universe)

    logger.info(
        "투자자 수급 수집 시작: %s개 종목",
        total,
    )

    for index, stock in enumerate(universe, start=1):

        code = normalize_code(stock.get("code"))

        try:

            rows = collect_stock_investors(stock)

            if rows:

                all_rows.extend(rows)
                success_count += 1

            else:

                empty_count += 1

        except Exception as error:

            failed.append({
                "code": code or stock.get("code"),
                "name": stock.get("name"),
                "error": str(error),
            })

            logger.warning(
                "[%s/%s] 수집 실패 %s: %s",
                index,
                total,
                code,
                error,
            )

        if index % 50 == 0 or index == total:

            logger.info(
                "진행률 %s/%s · 성공 %s · 데이터 %s행 · 빈 데이터 %s · 실패 %s",
                index,
                total,
                success_count,
                len(all_rows),
                empty_count,
                len(failed),
            )

        if index < total and delay > 0:
            time.sleep(delay)

    # --------------------------------------
    # 전체 수집 결과 검사
    # --------------------------------------

    if not all_rows:
        raise RuntimeError(
            "투자자 수급 데이터가 없습니다. "
            "기존 ranking.json은 유지합니다."
        )

    all_rows = deduplicate_rows(all_rows)

    # --------------------------------------
    # 저장 데이터 생성
    # --------------------------------------

    result = {
        "updated_at": now_korea().isoformat(
            timespec="seconds"
        ),
        "total_count": total,
        "api_success_count": total - len(failed),
        "data_success_count": success_count,
        "empty_count": empty_count,
        "failed_count": len(failed),
        "failed": failed,
        "rows": all_rows,
    }

    # --------------------------------------
    # JSON 저장
    # --------------------------------------

    metadata = {
        key: value
        for key, value in result.items()
        if key != "rows"
    }

    save_ranking(
        all_rows,
        metadata=metadata,
    )

    logger.info("=" * 45)

    logger.info(
        "투자자 수급 수집 완료"
    )

    logger.info(
        "전체 종목: %s",
        total,
    )

    logger.info(
        "수집 성공: %s",
        success_count,
    )

    logger.info(
        "빈 데이터: %s",
        empty_count,
    )

    logger.info(
        "수집 실패: %s",
        len(failed),
    )

    logger.info(
        "최종 저장 데이터: %s행",
        len(all_rows),
    )

    logger.info("=" * 45)

    return result


# ==========================================
# 직접 실행
# ==========================================

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    try:

        result = collect_all_investors()

        print("\n수집 완료")
        print("전체 종목:", result["total_count"])
        print("수집 성공:", result["data_success_count"])
        print("수집 실패:", result["failed_count"])
        print("저장 행:", len(result["rows"]))

    except Exception:

        logger.exception(
            "투자자 수급 수집 작업 실패"
        )

        raise
