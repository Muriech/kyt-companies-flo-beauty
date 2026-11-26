"""Safaricom Daraja client. Raises MpesaError with safe, customer-friendly text; details go to the log."""
import base64
import logging
from datetime import datetime

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)
HOSTS = {"sandbox": "https://sandbox.safaricom.co.ke", "production": "https://api.safaricom.co.ke"}


class MpesaError(Exception):
    pass


class MpesaNotConfigured(MpesaError):
    pass


def _cfg():
    c = settings.MPESA
    missing = [k for k in ("CONSUMER_KEY", "CONSUMER_SECRET", "SHORTCODE", "PASSKEY", "CALLBACK_URL", "CALLBACK_SECRET") if not c.get(k)]
    if missing:
        log.error("M-Pesa not configured, missing: %s", ", ".join(missing))
        raise MpesaNotConfigured("M-Pesa payments are not available right now. Please contact the shop.")
    return c


def configured():
    try:
        _cfg()
        return True
    except MpesaNotConfigured:
        return False


def _base(c):
    return HOSTS["production" if c["ENVIRONMENT"] == "production" else "sandbox"]


def _token(c):
    tok = cache.get("mpesa_token")
    if tok:
        return tok
    try:
        r = requests.get(_base(c) + "/oauth/v1/generate?grant_type=client_credentials",
                         auth=(c["CONSUMER_KEY"], c["CONSUMER_SECRET"]), timeout=15)
        r.raise_for_status()
        tok = r.json()["access_token"]
    except Exception:
        log.exception("M-Pesa token request failed")
        raise MpesaError("Could not reach M-Pesa. Please try again in a moment.")
    cache.set("mpesa_token", tok, 3000)
    return tok


def _password(c, ts):
    return base64.b64encode(f"{c['SHORTCODE']}{c['PASSKEY']}{ts}".encode()).decode()


def stk_push(phone_plus254: str, amount: int, account_ref: str, description: str):
    c = _cfg()
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    body = {
        "BusinessShortCode": c["SHORTCODE"], "Password": _password(c, ts), "Timestamp": ts,
        "TransactionType": c["TRANSACTION_TYPE"], "Amount": int(amount),
        "PartyA": phone_plus254.lstrip("+"), "PartyB": c["SHORTCODE"], "PhoneNumber": phone_plus254.lstrip("+"),
        "CallBackURL": c["CALLBACK_URL"], "AccountReference": account_ref[:12], "TransactionDesc": description[:13],
    }
    try:
        r = requests.post(_base(c) + "/mpesa/stkpush/v1/processrequest", json=body, timeout=20,
                          headers={"Authorization": f"Bearer {_token(c)}"})
        data = r.json()
    except MpesaError:
        raise
    except Exception:
        log.exception("STK push request failed")
        raise MpesaError("Could not reach M-Pesa. Please try again in a moment.")
    if data.get("ResponseCode") != "0":
        log.error("STK push rejected: %s", data)
        raise MpesaError("M-Pesa could not send the payment prompt. Check the phone number and try again.")
    return data


def stk_query(checkout_request_id: str):
    """Ask Safaricom directly what happened to a request. Returns dict with ResultCode (int) when finished, or None while processing."""
    c = _cfg()
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    try:
        r = requests.post(_base(c) + "/mpesa/stkpushquery/v1/query", timeout=20,
                          json={"BusinessShortCode": c["SHORTCODE"], "Password": _password(c, ts), "Timestamp": ts,
                                "CheckoutRequestID": checkout_request_id},
                          headers={"Authorization": f"Bearer {_token(c)}"})
        data = r.json()
    except MpesaError:
        raise
    except Exception:
        log.exception("STK query failed")
        raise MpesaError("query failed")
    if "ResultCode" not in data:
        return None  # e.g. "The transaction is being processed"
    data["ResultCode"] = int(data["ResultCode"])
    return data
