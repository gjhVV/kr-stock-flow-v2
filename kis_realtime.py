import json
import os
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import streamlit as st

KST = timezone(timedelta(hours=9))
KIS_BASE_URL = "https://openapi.koreainvestment.com:9443"
KIS_PRICE_PATH = "/uapi/domestic-stock/v1/quotations/inquire-price"
KIS_PRICE_TR_ID = "FHKST01010100"

_TOKEN_CACHE_PATH = Path(tempfile.gettempdir()) / "streamlit_kis_realtime_token.json"
_LOCK = threading.Lock()
_QUOTE_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL_SEC = 10.0

_NAV_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 14; Galaxy) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36",
    "Referer": "https://m.stock.naver.com/",
    "Accept": "application/json, text/plain, */*",
}


def is_krx_market_open() -> bool:
    now = datetime.now(KST)
    if now.weekday() >= 5:
        return False
    hm = (now.hour, now.minute)
    return (9, 0) <= hm <= (15, 30)


def _get_kis_credentials() -> tuple[str, str]:
    app_key = os.getenv("KIS_APP_KEY", "").strip()
    app_secret = os.getenv("KIS_APP_SECRET", "").strip()
    if not app_key or not app_secret:
        try:
            app_key = str(st.secrets.get("KIS_APP_KEY", "")).strip()
            app_secret = str(st.secrets.get("KIS_APP_SECRET", "")).strip()
        except Exception:
            pass
    return app_key, app_secret


def has_kis_credentials() -> bool:
    k, s = _get_kis_credentials()
    return bool(k and s)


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


def _get_kis_token(app_key: str, app_secret: str, force_refresh: bool = False) -> str:
    with _LOCK:
        now = time.time()
        if not force_refresh and _TOKEN_CACHE_PATH.exists():
            try:
                saved = json.loads(_TOKEN_CACHE_PATH.read_text(encoding="utf-8"))
                if saved.get("access_token") and now < float(saved.get("expires_at", 0)) - 120:
                    return saved["access_token"]
            except Exception:
                pass

        resp = requests.post(
            f"{KIS_BASE_URL}/oauth2/tokenP",
            json={
                "grant_type": "client_credentials",
                "appkey": app_key,
                "appsecret": app_secret,
            },
            timeout=8,
        )
        resp.raise_for_status()
        data = resp.json()
        token = data.get("access_token")
        if not token:
            raise RuntimeError(f"KIS 토큰 발급 실패: {data}")

        expires_at = now + float(data.get("expires_in", 86400))
        try:
            _TOKEN_CACHE_PATH.write_text(
                json.dumps({"access_token": token, "expires_at": expires_at}),
                encoding="utf-8",
            )
        except OSError:
            pass
        return token


def _fetch_from_kis(code: str) -> dict | None:
    app_key, app_secret = _get_kis_credentials()
    if not app_key or not app_secret:
        return None

    token = _get_kis_token(app_key, app_secret)
    headers = {
        "content-type": "application/json; charset=utf-8",
        "authorization": f"Bearer {token}",
        "appkey": app_key,
        "appsecret": app_secret,
        "tr_id": KIS_PRICE_TR_ID,
        "custtype": "P",
    }
    params = {
        "FID_COND_MRKT_DIV_CODE": "J",
        "FID_INPUT_ISCD": code,
    }
    resp = requests.get(f"{KIS_BASE_URL}{KIS_PRICE_PATH}", headers=headers, params=params, timeout=8)
    if resp.status_code == 401:
        token = _get_kis_token(app_key, app_secret, force_refresh=True)
        headers["authorization"] = f"Bearer {token}"
        resp = requests.get(f"{KIS_BASE_URL}{KIS_PRICE_PATH}", headers=headers, params=params, timeout=8)

    resp.raise_for_status()
    payload = resp.json()
    if str(payload.get("rt_cd", "0")) != "0":
        return None

    out = payload.get("output") or {}
    price = _parse_num(out.get("stck_prpr"))
    if price is None or price <= 0:
        return None

    change = _parse_num(out.get("prdy_vrss"))
    rate = _parse_num(out.get("prdy_ctrt"))

    return {
        "code": code,
        "price": round(price),
        "change": round(change) if change is not None else 0,
        "change_rate": round(rate, 2) if rate is not None else 0.0,
        "source": "KIS",
        "updated_at": datetime.now(KST).strftime("%H:%M:%S"),
    }


def _fetch_from_naver_basic(code: str) -> dict | None:
    url = f"https://m.stock.naver.com/api/stock/{code}/basic"
    resp = requests.get(url, headers=_NAV_HEADERS, timeout=6)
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
        "source": "네이버",
        "updated_at": datetime.now(KST).strftime("%H:%M:%S"),
    }


def _fetch_from_naver_polling(code: str) -> dict | None:
    url = f"https://polling.finance.naver.com/api/realtime?query=SERVICE_ITEM:{code}"
    resp = requests.get(url, headers=_NAV_HEADERS, timeout=6)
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
        "source": "네이버",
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
    for fetcher in (_fetch_from_kis, _fetch_from_naver_basic, _fetch_from_naver_polling):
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


def fetch_quotes_batch(codes: list[str], delay_sec: float = 0.06) -> dict[str, dict]:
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
