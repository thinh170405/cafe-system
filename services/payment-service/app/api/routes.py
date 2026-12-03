from collections.abc import AsyncIterator
from datetime import date
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import HTMLResponse
from app.core.config import settings
from app.core.access import actor, require_roles
from app.core.database import sessions
from app.repositories.payments import PaymentRepository
from app.schemas.payments import (
    Callback,
    CreatePayment,
    CreateTablePayment,
    InvoiceView,
    PaymentHistory,
    PaymentDetail,
    TableInvoiceView,
    TablePaymentDetail,
)
from app.services.payments import PaymentService

router = APIRouter()
cashier = Depends(require_roles("cashier", "admin", "manager"))


async def get_service() -> AsyncIterator[PaymentService]:
    async with sessions.begin() as session:
        yield PaymentService(PaymentRepository(session))


Service = Annotated[PaymentService, Depends(get_service)]


@router.get("/table-payments/tables/{table_id}/bill", dependencies=[cashier])
async def table_bill(
    table_id: UUID, service: Service, user: Annotated[UUID, Depends(actor)]
) -> dict:
    return await service.table_bill(table_id, user)


@router.get("/table-payments/tables/{table_id}/active", dependencies=[cashier])
async def active_table_payment(
    table_id: UUID, service: Service
) -> TablePaymentDetail | None:
    row = await service.repo.current_table_payment(table_id)
    return TablePaymentDetail.model_validate(row) if row is not None else None


@router.get("/table-payments/tables/{table_id}/latest", dependencies=[cashier])
async def latest_table_payment(
    table_id: UUID, service: Service
) -> TablePaymentDetail | None:
    row = await service.repo.latest_completed_table_payment(table_id)
    return TablePaymentDetail.model_validate(row) if row is not None else None


@router.post("/table-payments", dependencies=[cashier])
async def create_table_payment(
    data: CreateTablePayment,
    request: Request,
    service: Service,
    user: Annotated[UUID, Depends(actor)],
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
) -> TablePaymentDetail:
    ip = request.client.host if request.client else "127.0.0.1"
    return TablePaymentDetail.model_validate(
        await service.create_table(data, key, user, ip)
    )


@router.get("/table-payments/{payment_id}", dependencies=[cashier])
async def get_table_payment(payment_id: UUID, service: Service) -> TablePaymentDetail:
    return TablePaymentDetail.model_validate(
        await service.get_table_payment(payment_id)
    )


@router.post("/table-payments/{payment_id}/reconcile", dependencies=[cashier])
async def reconcile_table_payment(
    payment_id: UUID, service: Service
) -> TablePaymentDetail:
    return TablePaymentDetail.model_validate(
        await service.reconcile_table(payment_id, str(settings.vnpay_server_ip))
    )


@router.get("/table-invoices/{payment_id}", dependencies=[cashier])
async def table_invoice(payment_id: UUID, service: Service) -> TableInvoiceView:
    return TableInvoiceView.model_validate(await service.table_invoice(payment_id))


@router.post("/payments", dependencies=[cashier])
async def create(
    data: CreatePayment,
    request: Request,
    service: Service,
    user: Annotated[UUID, Depends(actor)],
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)],
) -> PaymentDetail:
    ip = request.client.host if request.client else "127.0.0.1"
    return PaymentDetail.model_validate(await service.create(data, key, user, ip))


@router.get("/payments", dependencies=[cashier])
async def history(
    service: Service,
    user: Annotated[UUID, Depends(actor)],
    role: Annotated[str, Header(alias="X-User-Role")],
    day: date | None = None,
    page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaymentHistory:
    return await service.history(user, role, day, page, page_size)


@router.get("/payments/vnpay/config", dependencies=[cashier])
async def vnpay_config() -> dict[str, bool]:
    return {
        "enabled": settings.vnpay_enabled,
        "demo_qr_enabled": settings.demo_qr_enabled,
    }


@router.get("/payments/vnpay/ipn")
async def ipn(request: Request, service: Service) -> dict[str, str]:
    return await service.vnpay_ipn(request.query_params.multi_items())


@router.get("/payments/vnpay/return", response_class=HTMLResponse)
async def vnpay_return() -> str:
    """A browser redirect never changes the payment or the ledger."""
    return """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>VNPAY · Nếp Café</title>
<main style="max-width:32rem;margin:12vh auto;padding:1rem;font:1.1rem/1.6 system-ui;color:#244133">
<h1>Trở về từ VNPAY Sandbox</h1><p>Bạn có thể đóng trang này. Kết quả giao dịch và hóa đơn được hiển thị trên màn hình thu ngân sau khi quán nhận xác nhận từ VNPAY.</p></main></html>"""


@router.get("/payments/orders/{order_id}/active", dependencies=[cashier])
async def active_payment(order_id: UUID, service: Service) -> PaymentDetail | None:
    row = await service.active(order_id)
    return PaymentDetail.model_validate(row) if row is not None else None


@router.get("/payments/{payment_id}", dependencies=[cashier])
async def get(payment_id: UUID, service: Service) -> PaymentDetail:
    return PaymentDetail.model_validate(await service.get(payment_id))


@router.post("/payments/{payment_id}/reconcile", dependencies=[cashier])
async def reconcile(payment_id: UUID, service: Service) -> PaymentDetail:
    return PaymentDetail.model_validate(
        await service.reconcile(payment_id, str(settings.vnpay_server_ip))
    )


@router.get("/invoices/{order_id}", dependencies=[cashier])
async def invoice(order_id: UUID, service: Service) -> InvoiceView:
    return InvoiceView.model_validate(await service.invoice(order_id))


@router.post("/payments/{payment_id}/qr-callback")
async def callback(payment_id: UUID, data: Callback, service: Service) -> PaymentDetail:
    return PaymentDetail.model_validate(await service.callback(payment_id, data.status))
