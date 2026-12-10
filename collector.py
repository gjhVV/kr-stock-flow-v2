import argparse
import json
import logging
import os
import threading
import time

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from config import (
    KST,
    DATA_DIR,
    RANKING_FILE,
    PRICE_HISTORY_FILE,
    INVESTORS,
    REQUEST_DELAY,
)

from stock_universe import (
    load_stock_universe,
    update_stock_universe,
)

from naver_client import (
    get_investor_data,
    get_price_history,
    parse_number,
    close_session,
)


# ==========================================
# 자동 최적화 설정
# ==========================================

INITIAL_WORKERS = int(os.getenv("AUTO_WORKERS_INIT", "10"))
MIN_WORKERS = int(os.getenv("AUTO_WORKERS_MIN", "2"))
MAX_WORKERS_LIMIT = int(os.getenv("AUTO_WORKERS_MAX", "16"))

BASE_DELAY = float(os.getenv("AUTO_BASE_DELAY", str(min(max(REQUEST_DELAY, 0.05), 0.12))))
MIN_DELAY = float(os.getenv("AUTO_MIN_DELAY", "0.04"))
MAX_DELAY = float(os.getenv("AUTO_MAX_DELAY", "1.00"))

WINDOW_SIZE = int(os.getenv("AUTO_WINDOW_SIZE", "100"))
MAX_STOCK_RETRIES = 1
RETRY_BACKOFF_SEC = 0.25
MIN_SUCCESS_RATIO = 0.50

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

_thread_local = threading.local()


# ==========================================
# 동적 속도/동시성 컨트롤러
# ==========================================

class AdaptiveRateController:
    """실패율과 응답 오류를 기준으로 워커 수와 요청 간격을 자동 조절합니다."""

    def __init__(
        self,
        init_workers: int = INITIAL_WORKERS,
        min_workers: int = MIN_WORKERS,
        max_workers: int = MAX_WORKERS_LIMIT,
        init_delay: float = BASE_DELAY,
        min_delay: float = MIN_DELAY,
        max_delay: float = MAX_DELAY,
        window_size: int = WINDOW_SIZE,
    ):
        self.lock = threading.Lock()
        self.min_workers = max(1, min_workers)
        self.max_workers = max(self.min_workers, max_workers)
        self.current_workers = min(max(init_workers, self.min_workers), self.max_workers)

        self.min_delay = max(0.0, min_delay)
        self.max_delay = max(self.min_delay, max_delay)
        self.current_delay = min(max(init_delay, self.min_delay), self.max_delay)

        self.window_size = max(20, window_size)
        self.window_total = 0
        self.window_failures = 0
        self.throttle_hits = 0

    def get_delay(self) -> float:
        with self.lock:
            return self.current_delay

    def get_target_workers(self) -> int:
        with self.lock:
            return self.current_workers

    def record_outcome(self, success: bool, throttled: bool = False):
        with self.lock:
            self.window_total += 1
            if not success:
                self.window_failures += 1
            if throttled:
                self.throttle_hits += 1

            if throttled:
                old_workers = self.current_workers
                old_delay = self.current_delay
                self.current_workers = max(self.min_workers, self.current_workers - 2)
                self.current_delay = min(self.max_delay, round(self.current_delay * 1.5 + 0.05, 4))
                if (old_workers, old_delay) != (self.current_workers, self.current_delay):
                    logger.info(
                        "[자동최적화-감속(차단/제한)] workers %s->%s, delay %.3fs->%.3fs",
                        old_workers,
                        self.current_workers,
                        old_delay,
                        self.current_delay,
                    )

            if self.window_total >= self.window_size:
                fail_rate = self.window_failures / self.window_total
                old_workers = self.current_workers
                old_delay = self.current_delay

                if fail_rate >= 0.15 or self.throttle_hits > 0:
                    self.current_workers = max(self.min_workers, self.current_workers - 2)
                    self.current_delay = min(self.max_delay, round(self.current_delay * 1.35 + 0.03, 4))
                    reason = f"실패율 {fail_rate:.1%} / 제한 {self.throttle_hits}회"
                elif fail_rate <= 0.02 and self.throttle_hits == 0:
                    self.current_workers = min(self.max_workers, self.current_workers + 2)
                    self.current_delay = max(self.min_delay, round(self.current_delay * 0.85, 4))
                    reason = f"안정(실패율 {fail_rate:.1%})"
                else:
                    reason = f"유지(실패율 {fail_rate:.1%})"

                if (old_workers, old_delay) != (self.current_workers, self.current_delay):
                    logger.info(
                        "[자동최적화-%s] workers %s->%s, delay %.3fs->%.3fs",
                        reason,
                        old_workers,
                        self.current_workers,
                        old_delay,
                        self.current_delay,
                    )

                self.window_total = 0
                self.window_failures = 0
                self.throttle_hits = 0


def _is_throttle_error(error: Exception | None) -> bool:
    if error is None:
        return False
    msg = str(error).lower()
    return any(token in msg for token in ("429", "too many", "rate", "forbidden", "403", "503", "timeout"))


def wait_request_interval(delay: float):
    if delay <= 0:
        return
    last_time = getattr(_thread_local, "last_request_time", 0.0)
    now = time.monotonic()
    wait = delay - (now - last_time)
    if wait > 0:
        time.sleep(wait)
    _thread_local.last_request_time = time.monotonic()


# ==========================================
# 종목 목록 확보 및 샤드 분할
# ==========================================

def ensure_stock_universe(skip_update: bool = False):
    logger.info("국내 주식 종목 목록 확인")
    stocks = []

    try:
        stocks = load_stock_universe()
        if stocks:
            logger.info("기존 종목 목록 확인: %s개", len(stocks))
    except Exception as error:
        logger.warning("기존 종목 목록 읽기 실패: %s", error)
        stocks = []

    if not skip_update:
        try:
            logger.info("종목 목록 갱신 시작")
            payload = update_stock_universe()
            logger.info(
                "종목 목록 갱신 완료: 전체 %s개 | 시장별: %s",
                payload.get("total_count"),
                payload.get("markets"),
            )
            stocks = load_stock_universe()
        except Exception as error:
            logger.exception("종목 목록 갱신 실패")
            if not stocks:
                raise RuntimeError("종목 목록 확보 실패. 기존 종목 목록도 없습니다.") from error
            logger.warning("기존 종목 목록으로 수집을 진행합니다: %s개", len(stocks))

    if not stocks:
        raise RuntimeError("수집 대상 종목이 없습니다.")

    market_counts = {}
    for stock in stocks:
        market = stock.get("market", "UNKNOWN")
        market_counts[market] = market_counts.get(market, 0) + 1

    logger.info("최종 수집 대상: %s개 | 시장별: %s", len(stocks), market_counts)
    return stocks


def filter_shard_stocks(stocks, shard: int = 0, total_shards: int = 1):
    if total_shards <= 1:
        return stocks
    if shard < 0 or shard >= total_shards:
        raise ValueError(f"잘못된 shard 값: {shard} (total_shards={total_shards})")
    filtered = [
        stock for idx, stock in enumerate(stocks)
        if idx % total_shards == shard
    ]
    logger.info(
        "샤드 분할: %s/%s -> %s개 종목",
        shard + 1,
        total_shards,
        len(filtered),
    )
    return filtered


# ==========================================
# JSON 로딩 / 원자적 저장
# ==========================================

def load_json(path):
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as error:
        logger.error("기존 데이터 읽기 실패: %s - %s", path, error)
        raise RuntimeError(f"기존 데이터 손상 가능성: {path}") from error


def save_json_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    try:
        with temp_path.open("w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
            file.flush()
        temp_path.replace(path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


# ==========================================
# 투자자 데이터 변환
# ==========================================

INVESTOR_MAPPING = {
    "FOREIGN": "외국인",
    "INSTITUTION": "기관",
    "INDIVIDUAL": "개인",
    "외국인": "외국인",
    "기관": "기관",
    "개인": "개인",
}


def normalize_investor(value):
    if value is None:
        return None
    value = str(value).strip()
    return INVESTOR_MAPPING.get(value.upper(), INVESTOR_MAPPING.get(value))


def collect_investor_rows(stock, trend):
    rows = []
    if not isinstance(trend, list):
        raise ValueError(f"투자자 데이터 배열 오류 (type={type(trend).__name__})")

    for item in trend:
        if not isinstance(item, dict):
            continue

        investor = (
            item.get("investorCode")
            or item.get("investorName")
            or item.get("investor")
        )
        investor_name = normalize_investor(investor)
        if investor_name not in INVESTORS:
            continue

        quantity = parse_number(
            item.get("netVolume")
            if item.get("netVolume") is not None
            else item.get("netQuantity")
            if item.get("netQuantity") is not None
            else item.get("net_quantity")
        )
        amount = parse_number(
            item.get("netAmount")
            if item.get("netAmount") is not None
            else item.get("net_amount")
        )
        traded_date = item.get("localTradedAt") or item.get("date")

        if quantity is None or amount is None or not traded_date:
            continue

        rows.append({
            "code": stock["code"],
            "name": stock["name"],
            "market": stock["market"],
            "investor": investor_name,
            "net_quantity": quantity,
            "net_amount": amount,
            "date": str(traded_date)[:10],
        })

    return rows


# ==========================================
# 기존 데이터 인덱스
# ==========================================

def index_old_ranking(payload):
    stocks = payload.get("stocks", [])
    if not isinstance(stocks, list):
        return {}
    result = {}
    for row in stocks:
        if not isinstance(row, dict):
            continue
        code = str(row.get("code", ""))
        if code:
            result.setdefault(code, []).append(row)
    return result


def index_old_prices(payload):
    stocks = payload.get("stocks", {})
    if not isinstance(stocks, dict):
        return {}
    return stocks


# ==========================================
# 종목별 데이터 수집
# ==========================================

def _fetch_investor(stock, controller: AdaptiveRateController):
    code = stock["code"]
    last_error = None
    for attempt in range(MAX_STOCK_RETRIES + 1):
        try:
            wait_request_interval(controller.get_delay())
            trend = get_investor_data(code)
            rows = collect_investor_rows(stock, trend)
            if not rows:
                raise ValueError(
                    f"유효한 투자자 데이터가 없습니다. (raw_len={len(trend) if isinstance(trend, list) else 'non-list'}, INVESTORS={INVESTORS})"
                )
            return rows, None
        except Exception as error:
            last_error = error
            if attempt < MAX_STOCK_RETRIES:
                time.sleep(RETRY_BACKOFF_SEC * (attempt + 1))
    return None, last_error


def _fetch_price(stock, controller: AdaptiveRateController):
    code = stock["code"]
    last_error = None
    for attempt in range(MAX_STOCK_RETRIES + 1):
        try:
            wait_request_interval(controller.get_delay())
            history = get_price_history(code)
            if not history:
                raise ValueError("유효한 주가 데이터가 없습니다.")
            return {
                "code": code,
                "name": stock["name"],
                "market": stock["market"],
                "price_history": history,
                "latest": history[-1],
            }, None
        except Exception as error:
            last_error = error
            if attempt < MAX_STOCK_RETRIES:
                time.sleep(RETRY_BACKOFF_SEC * (attempt + 1))
    return None, last_error


def collect_one_stock(stock, controller: AdaptiveRateController):
    code = stock["code"]
    investor_rows, investor_error = _fetch_investor(stock, controller)
    price_result, price_error = _fetch_price(stock, controller)

    success = investor_rows is not None or price_result is not None
    throttled = _is_throttle_error(investor_error) or _is_throttle_error(price_error)
    controller.record_outcome(success=success, throttled=throttled)

    return {
        "code": code,
        "name": stock["name"],
        "investor_rows": investor_rows,
        "price": price_result,
        "investor_error": investor_error,
        "price_error": price_error,
        "success": success,
    }


# ==========================================
# 데이터 병합
# ==========================================

def merge_ranking(old_payload, new_results):
    old_index = index_old_ranking(old_payload)
    result = {}

    for item in new_results:
        code = item["code"]
        if item["investor_rows"] is not None:
            result[code] = item["investor_rows"]
        elif code in old_index:
            result[code] = old_index[code]

    rows = []
    seen = set()
    for code in sorted(result):
        for row in result[code]:
            key = (row.get("code"), row.get("investor"), row.get("date"))
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)

    return rows


def merge_prices(old_payload, new_results):
    old_prices = index_old_prices(old_payload)
    result = dict(old_prices)

    for item in new_results:
        code = item["code"]
        if item["price"] is not None:
            result[code] = item["price"]

    return result


# ==========================================
# 전체 종목 수집
# ==========================================

def collect_all_stocks(
    init_workers: int = INITIAL_WORKERS,
    shard: int = 0,
    total_shards: int = 1,
    skip_universe_update: bool = False,
):
    all_stocks = ensure_stock_universe(skip_update=skip_update)
    stocks = filter_shard_stocks(all_stocks, shard=shard, total_shards=total_shards)

    if not stocks:
        raise RuntimeError("수집 대상 종목이 없습니다.")

    old_ranking = load_json(RANKING_FILE)
    old_prices = load_json(PRICE_HISTORY_FILE)

    controller = AdaptiveRateController(init_workers=init_workers)

    logger.info(
        "자동최적화 수집 시작: %s개 종목 | 초기 workers=%s (범위 %s~%s) | 초기 delay=%.3fs",
        len(stocks),
        controller.current_workers,
        controller.min_workers,
        controller.max_workers,
        controller.current_delay,
    )

    results = []
    success_count = 0
    failure_count = 0
    logged_err_samples = 0
    start_time = time.monotonic()
    total = len(stocks)
    processed = 0

    idx = 0

    while idx < total:
        active_workers = controller.get_target_workers()
        batch_size = max(active_workers * 6, 40)
        batch = stocks[idx : idx + batch_size]
        idx += len(batch)

        with ThreadPoolExecutor(max_workers=active_workers) as executor:
            futures = {
                executor.submit(collect_one_stock, stock, controller): stock
                for stock in batch
            }

            for future in as_completed(futures):
                processed += 1
                stock = futures[future]
                try:
                    item = future.result()
                    results.append(item)
                    if item["success"]:
                        success_count += 1
                    else:
                        failure_count += 1

                    if (
                        (item["investor_error"] is not None or item["price_error"] is not None)
                        and logged_err_samples < 5
                    ):
                        logged_err_samples += 1
                        logger.warning(
                            "[진단샘플 %s/%s] %s %s | investor_err=%r | price_err=%r",
                            logged_err_samples,
                            5,
                            stock["code"],
                            stock["name"],
                            item["investor_error"],
                            item["price_error"],
                        )

                    if processed % 250 == 0 or processed == total or not item["success"]:
                        logger.info(
                            "[%s/%s] %s %s | 수급:%s 주가:%s | workers=%s delay=%.3fs",
                            processed,
                            total,
                            stock["code"],
                            stock["name"],
                            "성공" if item["investor_rows"] is not None else "실패",
                            "성공" if item["price"] is not None else "실패",
                            controller.get_target_workers(),
                            controller.get_delay(),
                        )
                except Exception:
                    failure_count += 1
                    controller.record_outcome(success=False, throttled=False)
                    logger.exception("%s 작업 오류", stock["code"])

    elapsed = time.monotonic() - start_time
    ratio = success_count / total if total else 0

    logger.info(
        "수집 완료 | 성공 %s | 실패 %s | 최종 workers=%s delay=%.3fs | 소요 %.1f초",
        success_count,
        failure_count,
        controller.get_target_workers(),
        controller.get_delay(),
        elapsed,
    )

    if ratio < MIN_SUCCESS_RATIO:
        raise RuntimeError(
            "전체 성공률이 기준보다 낮습니다. 기존 데이터 저장을 중단합니다."
        )

    ranking_rows = merge_ranking(old_ranking, results)
    price_data = merge_prices(old_prices, results)

    fresh_ranking_count = sum(item["investor_rows"] is not None for item in results)
    fresh_price_count = sum(item["price"] is not None for item in results)

    if fresh_ranking_count == 0:
        logger.warning(
            "신규 투자자 데이터가 0건입니다. 기존 데이터(%s행) 및 주가 데이터(%s종목)를 기준으로 진행합니다.",
            len(ranking_rows),
            len(price_data),
        )

    if not ranking_rows and not price_data:
        raise RuntimeError("저장할 투자자 및 주가 데이터가 없습니다.")

    return {
        "ranking": ranking_rows,
        "prices": price_data,
        "success_count": success_count,
        "failure_count": failure_count,
        "total_count": total,
        "investor_success_count": fresh_ranking_count,
        "price_success_count": fresh_price_count,
        "elapsed_seconds": round(elapsed, 2),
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
        "investor_success_count": result["investor_success_count"],
        "stocks": result["ranking"],
    }

    price_payload = {
        "updated_at": updated_at,
        "total_count": len(result["prices"]),
        "success_count": result["price_success_count"],
        "stocks": result["prices"],
    }

    ranking_temp = RANKING_FILE.with_suffix(".json.tmp")
    price_temp = PRICE_HISTORY_FILE.with_suffix(".json.tmp")

    try:
        for path, payload in (
            (ranking_temp, ranking_payload),
            (price_temp, price_payload),
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8") as file:
                json.dump(
                    payload,
                    file,
                    ensure_ascii=False,
                    allow_nan=False,
                    separators=(",", ":"),
                )
                file.flush()

        ranking_temp.replace(RANKING_FILE)
        price_temp.replace(PRICE_HISTORY_FILE)
    finally:
        for path in (ranking_temp, price_temp):
            if path.exists():
                path.unlink()

    logger.info("데이터 저장 완료")


# ==========================================
# CLI 및 메인 실행
# ==========================================

def parse_args():
    parser = argparse.ArgumentParser(description="KR Stock Flow Auto-Tuned Collector")
    parser.add_argument("--workers", type=int, default=INITIAL_WORKERS)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--total-shards", type=int, default=1)
    parser.add_argument("--skip-universe-update", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    start = time.monotonic()

    logger.info("국내 주식 데이터 수집 시작")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    try:
        result = collect_all_stocks(
            init_workers=args.workers,
            shard=args.shard,
            total_shards=args.total_shards,
            skip_universe_update=args.skip_universe_update,
        )
        save_collection_result(result)
        logger.info(
            "전체 작업 완료 | 수급 성공 %s | 주가 성공 %s | 소요 %.1f초",
            result["investor_success_count"],
            result["price_success_count"],
            time.monotonic() - start,
        )
    finally:
        close_session()


if __name__ == "__main__":
    main()
