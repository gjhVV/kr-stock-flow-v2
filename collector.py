
import json
import time
import logging

from datetime import datetime
from pathlib import Path

from config import (
    KST,
    DATA_DIR,
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    STOCK_LIST_FILE,
    INVESTORS,
    REQUEST_DELAY,
)

from stock_universe import load_stock_universe

from naver_client import (
    get_investor_data,
    get_price_history,
)


# ==========================================
# 로그 설정
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(__name__)


# ==========================================
# 안전한 JSON 저장
# ==========================================

def save_json_atomic(path, data):
    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temp_path = path.with_suffix(
        path.suffix + ".tmp"
    )

    with temp_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )

        file.flush()

    # 기존 파일은 완성된 새 파일로만 교체
    temp_path.replace(path)


# ==========================================
# 투자자 데이터 변환
# ==========================================

def collect_investor_rows(stock, trend):
    rows = []

    for item in trend:

        if not isinstance(item, dict):
            continue

        investor = (
            item.get("investorCode")
            or item.get("investorName")
            or item.get("investor")
        )

        # 실제 API 필드 확인 후 매핑 확정 예정
        investor_mapping = {
            "FOREIGN": "외국인",
            "INSTITUTION": "기관",
            "INDIVIDUAL": "개인",
            "외국인": "외국인",
            "기관": "기관",
            "개인": "개인",
        }

        investor_name = investor_mapping.get(
            str(investor).strip().upper(),
            investor_mapping.get(str(investor).strip()),
        )

        if investor_name not in INVESTORS:
            continue

        net_quantity = (
            item.get("netVolume")
            or item.get("netQuantity")
            or item.get("net_quantity")
        )

        net_amount = (
            item.get("netAmount")
            or item.get("net_amount")
        )

        rows.append({
            "code": stock["code"],
            "name": stock["name"],
            "market": stock["market"],
            "investor": investor_name,
            "net_quantity": net_quantity,
            "net_amount": net_amount,
            "date": (
                item.get("localTradedAt")
                or item.get("date")
            ),
        })

    return rows


# ==========================================
# 전체 종목 수집
# ==========================================

def collect_all_stocks():
    stocks = load_stock_universe()

    if not stocks:
        raise RuntimeError(
            "수집 대상 종목이 없습니다."
        )

    logger.info(
        "수집 시작: 전체 %s개 종목",
        len(stocks),
    )

    ranking_rows = []
    price_data = {}

    success_count = 0
    failure_count = 0

    for index, stock in enumerate(stocks, start=1):

        code = stock["code"]

        logger.info(
            "[%s/%s] %s %s",
            index,
            len(stocks),
            code,
            stock["name"],
        )

        try:
            trend = get_investor_data(code)

            rows = collect_investor_rows(
                stock,
                trend,
            )

            if rows:
                ranking_rows.extend(rows)

            history = get_price_history(code)

            price_data[code] = {
                "code": code,
                "name": stock["name"],
                "market": stock["market"],
                "price_history": history,
                "latest": history[-1],
            }

            success_count += 1

        except Exception as error:

            failure_count += 1

            logger.warning(
                "%s 수집 실패: %s",
                code,
                error,
            )

        time.sleep(REQUEST_DELAY)

    logger.info(
        "수집 완료: 성공 %s / 실패 %s",
        success_count,
        failure_count,
    )

    if success_count == 0:
        raise RuntimeError(
            "전체 수집 실패. 기존 데이터를 유지합니다."
        )

    if not ranking_rows:
        raise RuntimeError(
            "투자자 데이터가 없습니다. 기존 데이터를 유지합니다."
        )

    return {
        "ranking": ranking_rows,
        "prices": price_data,
        "success_count": success_count,
        "failure_count": failure_count,
        "total_count": len(stocks),
    }


# ==========================================
# 결과 저장
# ==========================================

def save_collection_result(result):
    updated_at = datetime.now(KST).isoformat()

    ranking_payload = {
        "updated_at": updated_at,
        "total_count": result["total_count"],
        "success_count": result["success_count"],
        "failure_count": result["failure_count"],
        "stocks": result["ranking"],
    }

    price_payload = {
        "updated_at": updated_at,
        "total_count": len(result["prices"]),
        "stocks": result["prices"],
    }

    save_json_atomic(
        RANKING_FILE,
        ranking_payload,
    )

    save_json_atomic(
        PRICE_HISTORY_FILE,
        price_payload,
    )

    logger.info("JSON 저장 완료")


# ==========================================
# 실행
# ==========================================

def main():
    logger.info("국내 주식 데이터 수집 시작")

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    result = collect_all_stocks()

    save_collection_result(result)

    logger.info("전체 작업 완료")


if __name__ == "__main__":
    main()
