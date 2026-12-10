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
        stocks =
