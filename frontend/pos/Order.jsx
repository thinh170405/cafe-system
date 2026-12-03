import React, { useState } from 'react';
import {
  Plus,
  Check,
  ReceiptText,
  RefreshCw,
} from 'lucide-react';
import { api, money, shortId, time } from '../api';
import { useData } from '../hooks';
import { Badge, Dialog, ErrorLine } from '../ui';
export function Order({ id, table, user, revision, reload, notices, onAdd }) {
  const order = useData(id, () => api('/orders/' + id), revision);
  const o = order.data;
  const [dialog, setDialog] = useState(''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const canPay = ['cashier', 'admin', 'manager'].includes(user.role);
  async function mutate(path, method, body) {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      await api('/orders/' + id + path, { method, body });
      setDialog('');
      reload();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="section-head">
        <div>
          <h1>Đơn #{shortId(id)}</h1>
          <p>
            {table.name}
            {o ? ' · ' + time(o.created_at) : ''}
          </p>
        </div>
        {o && <Badge value={o.status} />}
      </div>
      <ErrorLine text={order.error || error} />
      {o && (
        <div className="split">
          <section className="panel">
            <div className="panel-head">
              <h2>Chi tiết món</h2>
              <ReceiptText size={20} />
            </div>
            {o.items.map((i) => (
              <div className="item-line" key={i.id}>
                <span className="quantity">{i.quantity}×</span>
                <div>
                  <b>{i.product_name}</b>
                  <small>
                    {[...i.options_json.map((x) => x.name), i.note]
                      .filter(Boolean)
                      .join(' · ')}
                  </small>
                </div>
                <strong>{money(i.unit_price * i.quantity)}</strong>
              </div>
            ))}
            <div className="total">
              <span>Tổng tiền</span>
              <b>{money(o.subtotal)}</b>
            </div>
            {o.item_changes?.length > 0 && (
              <>
                <h3>Yêu cầu gọi thêm</h3>
                {o.item_changes.map((c) => (
                  <p key={c.id}>
                    #{shortId(c.id)} ·{' '}
                    {
                      {
                        PENDING: 'Đang kiểm tra kho',
                        REJECTED: 'Bị từ chối',
                        ACCEPTED: 'Đã thêm món',
                      }[c.status]
                    }{' '}
                    {c.reason}
                  </p>
                ))}
              </>
            )}
          </section>
          <aside className="panel side-detail">
            <h2>Xử lý đơn</h2>
            <p className="muted">
              {
                {
                  PENDING: 'Đang chờ kho xác nhận nguyên liệu.',
                  CONFIRMED: 'Phiếu đã chuyển đến quầy pha chế.',
                  PREPARING: 'Barista đang chuẩn bị món.',
                  READY: 'Món đã sẵn sàng mang ra bàn.',
                  SERVED: 'Đơn sẵn sàng thanh toán.',
                  PAID: 'Đã ghi nhận tiền và lập hóa đơn.',
                  CANCELLED: 'Đơn đã hủy.',
                  REJECTED:
                    notices.find(
                      (n) =>
                        n.event_type === 'order.rejected' &&
                        n.payload.order_id === id
                    )?.message || 'Kho đã từ chối yêu cầu giữ nguyên liệu.',
                }[o.status]
              }
            </p>
            {['PENDING', 'CONFIRMED'].includes(o.status) &&
              ['waiter', 'cashier'].includes(user.role) && (
                <button className="secondary wide" onClick={onAdd}>
                  <Plus size={17} />
                  Gọi thêm món
                </button>
              )}
            {o.status === 'READY' && user.role === 'waiter' && (
              <button
                className="primary wide"
                disabled={busy}
                onClick={() => mutate('/status', 'PATCH', { status: 'SERVED' })}
              >
                <Check size={17} />
                Đã phục vụ
              </button>
            )}
            {o.status === 'SERVED' && canPay && (
              <p className="muted">Thanh toán toàn bộ các đợt gọi món tại trang Chi tiết bàn.</p>
            )}
            {o.status === 'PAID' && canPay && (
              <p className="muted">Hóa đơn gộp được lưu tại trang Chi tiết bàn.</p>
            )}
            {o.status === 'CONFIRMED' && canPay && (
              <button
                className="danger-link"
                onClick={() => setDialog('cancel')}
              >
                Hủy đơn
              </button>
            )}
            <button className="back" onClick={reload}>
              <RefreshCw size={15} />
              Cập nhật trạng thái
            </button>
          </aside>
        </div>
      )}
      {dialog === 'cancel' && (
        <Dialog
          title="Hủy đơn tại bàn?"
          onClose={() => {
            if (!busy) setDialog('');
          }}
        >
          <p>
            Quầy bar sẽ ngừng xử lý đơn. Nguyên liệu đã giữ sẽ được hoàn kho.
          </p>
          <ErrorLine text={error} />
          <button
            className="danger wide"
            disabled={busy}
            onClick={() => mutate('/cancel', 'POST')}
          >
            Xác nhận hủy đơn
          </button>
        </Dialog>
      )}
    </>
  );
}
