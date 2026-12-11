import threading
import time
from datetime import datetime, timedelta, timezone

import requests

KST = timezone(timedelta(hours=9))
_LOCK = threading.Lock()
_QUOTE_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL_SEC = 10.0

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 14; Galaxy) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36",
    "Referer": "https://m.stock.naver.com/",
    "Accept": "application/json, text/plain, */*",
}


def is_krx_market_open() -> bool:
    """KRX 정규장 운영 시간(평일 09:00 ~ 15:30 KST) 여부."""
    now = datetime.now(KST)
    if now.weekday() >= 5:
        return False
    hm = (now.hour, now.minute)
    return (9, 0) <= hm <= (15, 30)


def has_kis_credentials() -> bool:
    """네이버 시세 조회 모드이므로 별도 API 키 없이 사용 가능."""
    return True


def _parse_num(val):
    if val is None or isinstance(val, bool):
        return None
    s = str(val).replace(",", "").replace("+", "").replace("%", "").strip()
    if not s or s in {"-", "N/A"}:
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def _fetch_from_naver_basic(code: str) -> dict | None:
    url = f"https://m.stock.naver.com/api/stock/{code}/basic"
    resp = requests.get(url, headers=_HEADERS, timeout=6)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        return None

    price = _parse_num(data.get("closePrice") or data.get("nowVal") or data.get("stockEndPrice"))
    if price is None or price <= 0:
        return None

    change = _parse_num(data.get("compareToPreviousClosePrice") or data.get("changeVal"))
    rate = _parse_num(data.get("fluctuationsRatio") or data.get("changeRate"))

    if change is None:
        over = data.get("compareToPreviousPrice")
        if isinstance(over, dict):
            raw_chg = _parse_num(over.get("value") or over.get("text"))
            name_txt = str(over.get("name") or "").upper()
            if raw_chg is not None:
                change = -abs(raw_chg) if "FALL" in name_txt or "LOWER" in name_txt else abs(raw_chg)

    return {
        "code": code,
        "price": round(price),
        "change": round(change) if change is not None else 0,
        "change_rate": round(rate, 2) if rate is not None else 0.0,
        "updated_at": datetime.now(KST).strftime("%H:%M:%S"),
    }


def _fetch_from_naver_polling(code: str) -> dict | None:
    url = f"https://polling.finance.naver.com/api/realtime?query=SERVICE_ITEM:{code}"
    resp = requests.get(url, headers=_HEADERS, timeout=6)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        return None

    datas = (
        data.get("result", {})
        .get("areas", [{}])[0]
        .get("datas", [])
    ) if isinstance(data.get("result"), dict) else []

    if not datas or not isinstance(datas[0], dict):
        return None

    item = datas[0]
    price = _parse_num(item.get("nv"))
    if price is None or price <= 0:
        return None

    change = _parse_num(item.get("cv"))
    rate = _parse_num(item.get("cr"))
    risefall = str(item.get("rf") or "")
    if change is not None and risefall in {"4", "5"}:
        change = -abs(change)
    if rate is not None and risefall in {"4", "5"}:
        rate = -abs(rate)

    return {
        "code": code,
        "price": round(price),
        "change": round(change) if change is not None else 0,
        "change_rate": round(rate, 2) if rate is not None else 0.0,
        "updated_at": datetime.now(KST).strftime("%H:%M:%S"),
    }


def fetch_single_quote(code: str) -> dict | None:
    code = str(code).strip().zfill(6)
    now = time.time()

    with _LOCK:
        cached = _QUOTE_CACHE.get(code)
        if cached and now - cached[0] < _CACHE_TTL_SEC:
            return cached[1]

    result = None
    for fetcher in (_fetch_from_naver_basic, _fetch_from_naver_polling):
        try:
            result = fetcher(code)
            if result and result.get("price", 0) > 0:
                break
        except Exception:
            result = None

    if result and result.get("price", 0) > 0:
        with _LOCK:
            _QUOTE_CACHE[code] = (time.time(), result)
        return result

    return None


def fetch_quotes_batch(codes: list[str], delay_sec: float = 0.05) -> dict[str, dict]:
    """요청된 종목코드 목록의 네이버 현재가를 순차 조회."""
    quotes: dict[str, dict] = {}
    seen = set()
    for raw_code in codes:
        code = str(raw_code).strip().zfill(6)
        if not code or code in seen:
            continue
        seen.add(code)
        q = fetch_single_quote(code)
        if q:
            quotes[code] = q
        if delay_sec > 0:
            time.sleep(delay_sec)
    return quotes
