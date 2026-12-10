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
                self.throttle_hits
