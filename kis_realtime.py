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
_CACHE_TTL_SEC = 15.0


def _get_credentials() -> tuple[str, str]:
    app_key = os.getenv("KIS_APP_KEY", "").strip()
    app_secret = os.getenv("KIS_APP_SECRET", "").strip()
    if not app_key or not app_secret:
        try:
            app_key = str(st.secrets.get("KIS_APP_KEY", "")).strip()
            app_secret = str(st.secrets.get("KIS_APP_SECRET", "")).strip()
        except Exception:
            pass
    return app_key, app_secret


def is_krx_market_open() -> bool:
    """KRX 정규장 운영 시간(평일 09:00 ~ 15:30 KST) 여부."""
    now = datetime.now(KST)
    if now.weekday() >= 5:
        return False
    hm = (now.hour, now.minute)
    return (9, 0) <= hm <= (15, 30)


def has_kis_credentials() -> bool:
    k, s = _get_credentials()
    return bool(k and s)


def _get_access_token(app_key: str, app_secret: str, force_refresh: bool = False) -> str:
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


def fetch_single_quote(code: str) -> dict | None:
    code = str(code).strip().zfill(6)
    now = time.time()

    with _LOCK:
        cached = _QUOTE_CACHE.get(code)
        if cached and now - cached[0] < _CACHE_TTL_SEC:
            return cached[1]

    app_key, app_secret = _get_credentials()
    if not app_key or not app_secret:
        return None

    token = _get_access_token(app_key, app_secret)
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
        token = _get_access_token(app_key, app_secret, force_refresh=True)
        headers["authorization"] = f"Bearer {token}"
        resp = requests.get(f"{KIS_BASE_URL}{KIS_PRICE_PATH}", headers=headers, params=params, timeout=8)

    resp.raise_for_status()
    payload = resp.json()
    if str(payload.get("rt_cd", "0")) != "0":
        return None

    out = payload.get("output") or {}
    try:
        price = int(float(out.get("stck_prpr", 0)))
        change = int(float(out.get("prdy_vrss", 0)))
        rate = float(out.get("prdy_ctrt", 0.0))
        volume = int(float(out.get("acml_vol", 0)))
    except (ValueError, TypeError):
        return None

    if price <= 0:
        return None

    result = {
        "code": code,
        "price": price,
        "change": change,
        "change_rate": round(rate, 2),
        "volume": volume,
        "updated_at": datetime.now(KST).strftime("%H:%M:%S"),
    }

    with _LOCK:
        _QUOTE_CACHE[code] = (time.time(), result)

    return result


def fetch_quotes_batch(codes: list[str], delay_sec: float = 0.06) -> dict[str, dict]:
    """요청된 종목코드 목록을 초당 호출 제한(TPS)을 지키며 순차 조회."""
    quotes: dict[str, dict] = {}
    seen = set()
    for raw_code in codes:
        code = str(raw_code).strip().zfill(6)
        if not code or code in seen:
            continue
        seen.add(code)
        try:
            q = fetch_single_quote(code)
            if q:
                quotes[code] = q
        except Exception:
            continue
        if delay_sec > 0:
            time.sleep(delay_sec)
    return quotes
