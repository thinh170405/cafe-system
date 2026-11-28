import React, { useCallback, useEffect, useState } from 'react';
import { Invoice } from './Invoice';
import {
  Plus,
  Check,
  Wallet,
  ReceiptText,
  QrCode,
  RefreshCw,
} from 'lucide-react';
import { api, money, shortId, time } from '../api';
import { useData } from '../hooks';
import { Badge, Dialog, ErrorLine } from '../ui';
function Payment({ order, reload, close }) {
  const key = 'nep.payment.' + order.id;
  const [attempt, setAttempt] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(key));
    } catch {
      return null;
    }
  });
  const [method, setMethod] = useState(
      attempt?.provider || attempt?.method || 'cash'
    ),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const [setupTry, retrySetup] = useState(0);
  const setup = useData(
    'payment-setup-' + order.id,
    () =>
      Promise.all([
        api('/payments/vnpay/config'),
        api('/payments/orders/' + order.id + '/active'),
      ]),
    setupTry
  );
  const pay = useData(
    attempt?.id,
    () => api('/payments/' + attempt.id),
    revision
  );
  const record = pay.data || attempt;
  const save = useCallback(
    (a) => {
      setAttempt(a);
      if (a) localStorage.setItem(key, JSON.stringify(a));
      else localStorage.removeItem(key);
    },
    [key]
  );
  useEffect(() => {
    const active = setup.data?.[1];
    if (active) save(active);
  }, [setup.data, save]);
  useEffect(() => {
    if (record?.provider !== 'vnpay' || record.status !== 'pending') return;
    const timer = setInterval(() => setRevision((v) => v + 1), 3000);
    return () => clearInterval(timer);
  }, [record?.provider, record?.status]);
  useEffect(() => {
    if (pay.data?.provider === 'vnpay' && pay.data.status !== 'pending')
      reload();
  }, [pay.data?.provider, pay.data?.status, reload]);
  async function act(result) {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      let a = attempt;
      if (!a) {
        a = {
          method: method === 'vnpay' ? 'qr' : method,
          provider: method === 'vnpay' ? 'vnpay' : null,
          key: Array.from(crypto.getRandomValues(new Uint32Array(4)), (n) =>
            n.toString(16).padStart(8, '0')
          ).join(''),
        };
        save(a);
      }
      const value =
        result === 'reconcile'
          ? await api('/payments/' + a.id + '/reconcile', { method: 'POST' })
          : result
            ? await api('/payments/' + a.id + '/qr-callback', {
                method: 'POST',
                body: { status: result },
              })
            : await api('/payments', {
                method: 'POST',
                headers: { 'Idempotency-Key': a.key },
                body: {
                  order_id: order.id,
                  method: a.method,
                  provider: a.provider,
                },
              });
      save({ ...a, ...value });
      setRevision((v) => v + 1);
      reload();
    } catch (e) {
      setError(e.message);
      if (!result && (e.status === 422 || e.code === 'VNPAY_UNCONFIGURED'))
        save(null);
      if (e.code === 'PAYMENT_EXISTS') retrySetup((n) => n + 1);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      title="Thanh toán"
      onClose={() => {
        if (!busy) close();
      }}
    >
      <div className="total">
        <span>Đơn #{shortId(order.id)}</span>
        <b>{money(order.subtotal)}</b>
      </div>
      {!record?.status && (
        <>
          <label>Phương thức thanh toán</label>
          <div className="method">
            {[
              ['cash', 'Tiền mặt', Wallet],
              ['qr', 'QR giả lập', QrCode],
              ['vnpay', 'VNPAY Sandbox', QrCode],
            ].map(([m, n, I]) => (
              <button
                disabled={
                  busy ||
                  !!attempt ||
                  (m === 'vnpay' && !setup.data?.[0].enabled)
                }
                key={m}
                aria-pressed={m === method}
                onClick={() => setMethod(m)}
              >
                <I size={20} />
                {n}
              </button>
            ))}
          </div>
          {setup.data && !setup.data[0].enabled && (
            <p className="muted">
              Cần cấu hình tài khoản VNPAY Sandbox để mở cổng QR.
            </p>
          )}
          {setup.error && (
            <button
              className="secondary"
              onClick={() => retrySetup((n) => n + 1)}
            >
              Tải lại phương thức thanh toán
            </button>
          )}
          <button
            className="primary wide"
            disabled={busy || !setup.data}
            onClick={() => act()}
          >
            {busy
              ? 'Đang xử lý…'
              : attempt
                ? 'Gửi lại yêu cầu'
                : 'Xác nhận thanh toán'}
          </button>
        </>
      )}
      {record?.status === 'pending' && record.provider === 'vnpay' && (
        <>
          <p role="status">
            Đang chờ VNPAY xác nhận {money(record.amount)}. Quầy sẽ tự cập nhật
            khi có kết quả.
          </p>
          <a
            className="primary wide"
            href={record.checkout_url}
            target="_blank"
            rel="noopener noreferrer"
          >
            <QrCode size={18} /> Mở mã QR trên VNPAY
          </a>
          <button
            className="secondary wide"
            disabled={busy}
            onClick={() => act('reconcile')}
          >
            {busy ? 'Đang tra soát…' : 'Kiểm tra với VNPAY'}
          </button>
        </>
      )}
      {record?.status === 'pending' && record.provider !== 'vnpay' && (
        <>
          <div className="info">
            <QrCode />
            <p>
              Giao dịch QR giả lập đang chờ kết quả. Chọn kết quả để mô phỏng
              phản hồi ngân hàng.
            </p>
          </div>
          <button
            className="primary wide"
            disabled={busy}
            onClick={() => act('completed')}
          >
            Mô phỏng thành công
          </button>
          <button
            className="secondary wide"
            disabled={busy}
            onClick={() => act('failed')}
          >
            Mô phỏng thất bại
          </button>
        </>
      )}
      {record?.status === 'completed' && (
        <>
          <div className="success">
            <Check />
            Đã thanh toán {money(record.amount)}.
          </div>
          <button
            className="primary wide"
            onClick={() => {
              reload();
              close();
            }}
          >
            Về chi tiết đơn
          </button>
        </>
      )}
      {record?.status === 'failed' && (
        <>
          <p>Giao dịch thất bại. Đơn vẫn chờ thanh toán.</p>
          <button
            className="secondary"
            onClick={() => {
              save(null);
              setMethod('cash');
            }}
          >
            Tạo lượt thanh toán mới
          </button>
        </>
      )}
      <ErrorLine text={error || pay.error || setup.error} />
    </Dialog>
  );
}
export function Order({ id, table, user, revision, reload, notices, onAdd }) {
  const order = useData(id, () => api('/orders/' + id), revision);
  const o = order.data;
  const [dialog, setDialog] = useState(''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const canPay = ['cashier', 'admin'].includes(user.role);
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
              <button className="primary wide" onClick={() => setDialog('pay')}>
                <Wallet size={17} />
                Thu tiền
              </button>
            )}
            {o.status === 'PAID' && canPay && (
              <button
                className="primary wide"
                onClick={() => setDialog('invoice')}
              >
                <ReceiptText size={17} />
                Xem hóa đơn
              </button>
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
      {dialog === 'pay' && o && (
        <Payment order={o} close={() => setDialog('')} reload={reload} />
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
      {dialog === 'invoice' && (
        <Invoice
          orderId={id}
          tableName={table.name}
          revision={revision}
          onClose={() => setDialog('')}
        />
      )}
    </>
  );
}
