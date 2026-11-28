"""Sign VNPAY PAY 2.1.0 checkout, IPN and QueryDr messages for Sandbox."""

import hashlib
import hmac
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID, uuid4

import httpx

from app.core.access import failure
from app.core.config import settings

SANDBOX_PAY = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
SANDBOX_QUERY = "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
VIETNAM = timezone(timedelta(hours=7))
DATE_FORMAT = "%Y%m%d%H%M%S"
QUERY_RESPONSE_FIELDS = (
    "ResponseId",
    "Command",
    "ResponseCode",
    "Message",
    "TmnCode",
    "TxnRef",
    "Amount",
    "BankCode",
    "PayDate",
    "TransactionNo",
    "TransactionType",
    "TransactionStatus",
    "OrderInfo",
    "PromotionCode",
    "PromotionAmount",
)


def signature(message: str) -> str:
    secret = settings.vnpay_hash_secret.get_secret_value()
    if not secret:
        raise failure(503, "VNPAY_UNCONFIGURED", "VNPAY Sandbox is not configured")
    return hmac.new(secret.encode(), message.encode(), hashlib.sha512).hexdigest()


def valid_hash(message: str, supplied: str) -> bool:
    return bool(re.fullmatch(r"[a-fA-F0-9]{128}", supplied)) and hmac.compare_digest(
        signature(message), supplied.lower()
    )


def checkout(payment_id: UUID, amount: Decimal, ip: str) -> str:
    """Sign the server-side order total and a unique reference for this attempt."""
    if not settings.vnpay_enabled:
        raise failure(503, "VNPAY_UNCONFIGURED", "VNPAY Sandbox is not configured")
    if not Decimal(5000) <= amount <= Decimal("9999999999.99"):
        raise failure(422, "VNPAY_AMOUNT", "Amount is outside VNPAY limits")
    now = datetime.now(VIETNAM)
    params = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": settings.vnpay_tmn_code,
        "vnp_Amount": str(int(amount * 100)),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": payment_id.hex,
        "vnp_OrderInfo": f"Thanh toan cafe {payment_id.hex}",
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_BankCode": "VNPAYQR",
        "vnp_ReturnUrl": str(settings.vnpay_return_url),
        "vnp_IpAddr": ip,
        "vnp_CreateDate": now.strftime(DATE_FORMAT),
        "vnp_ExpireDate": (now + timedelta(minutes=15)).strftime(DATE_FORMAT),
    }
    query = urlencode(sorted(params.items()))
    return f"{SANDBOX_PAY}?{query}&vnp_SecureHash={signature(query)}"


def verified_ipn(items: Sequence[tuple[str, str]]) -> dict[str, str] | None:
    values = {k: v for k, v in items if k.startswith("vnp_")}
    if not settings.vnpay_enabled or len(values) != sum(
        k.startswith("vnp_") for k, _ in items
    ):
        return None
    supplied = values.pop("vnp_SecureHash", "")
    values.pop("vnp_SecureHashType", None)
    if values.get("vnp_TmnCode") != settings.vnpay_tmn_code:
        return None
    return values if valid_hash(urlencode(sorted(values.items())), supplied) else None


def matches_amount(values: Mapping[str, str], amount: Decimal) -> bool:
    value = values.get("vnp_Amount", "")
    return bool(re.fullmatch(r"[0-9]{1,12}", value)) and int(value) == amount * 100


async def query_status(
    payment_id: UUID, amount: Decimal, checkout_url: str, ip: str
) -> str:
    """Request and authenticate the gateway's own record when an IPN is delayed."""
    if not settings.vnpay_enabled:
        raise failure(503, "VNPAY_UNCONFIGURED", "VNPAY Sandbox is not configured")
    created = parse_qs(urlsplit(checkout_url).query)["vnp_CreateDate"][0]
    request = {
        "vnp_RequestId": uuid4().hex,
        "vnp_Version": "2.1.0",
        "vnp_Command": "querydr",
        "vnp_TmnCode": settings.vnpay_tmn_code,
        "vnp_TxnRef": payment_id.hex,
        "vnp_TransactionDate": created,
        "vnp_CreateDate": datetime.now(VIETNAM).strftime(DATE_FORMAT),
        "vnp_IpAddr": ip,
        "vnp_OrderInfo": f"Kiem tra thanh toan {payment_id.hex}",
    }
    request["vnp_SecureHash"] = signature("|".join(request.values()))
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.post(SANDBOX_QUERY, json=request)
            response.raise_for_status()
            raw = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise failure(503, "VNPAY_QUERY_UNAVAILABLE", "Cannot query VNPAY") from exc
    if not isinstance(raw, dict) or raw.get("vnp_ResponseCode") != "00":
        raise failure(
            503, "VNPAY_QUERY_UNAVAILABLE", "Gateway has not confirmed the transaction"
        )
    values = {k: str(v) for k, v in raw.items() if v is not None}
    message = "|".join(
        values.get("vnp_" + field, "") for field in QUERY_RESPONSE_FIELDS
    )
    if not (
        valid_hash(message, values.get("vnp_SecureHash", ""))
        and values.get("vnp_Command") == "querydr"
        and values.get("vnp_TransactionType") == "01"
        and values.get("vnp_TmnCode") == settings.vnpay_tmn_code
        and values.get("vnp_TxnRef") == payment_id.hex
        and matches_amount(values, amount)
    ):
        raise failure(502, "VNPAY_INVALID_RESULT", "Could not verify VNPAY response")
    return values.get("vnp_TransactionStatus", "")
