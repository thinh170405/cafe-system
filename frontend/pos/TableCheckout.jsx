import React, { useEffect, useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import { Check, QrCode, RefreshCw, Wallet } from 'lucide-react';
import { api, money, shortId } from '../api';
import { useData } from '../hooks';
import { Dialog, ErrorLine } from '../ui';

export function TableCheckout({ table, initialPayment = null, onClose, reload }) {
  const [method, setMethod] = useState('cash');
  const [payment, setPayment] = useState(initialPayment);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const setup = useData(
    'table-checkout-' + table.id,
    () => Promise.all([
      api('/table-payments/tables/' + table.id + '/bill'),
      api('/payments/vnpay/config'),
      api('/table-payments/tables/' + table.id + '/active'),
    ]),
    revision
  );
  const current = useData(
    payment?.id,
    () => api('/table-payments/' + payment.id),
    revision
  );
  const record = current.data || payment || setup.data?.[2];
  const bill = setup.data?.[0];
  const invoice = useData(
    record?.status === 'completed' ? record.id : null,
    () => api('/table-invoices/' + record.id),
    revision
  );
  useEffect(() => {
    if (!payment && setup.data?.[2]) setPayment(setup.data[2]);
  }, [payment, setup.data]);
  useEffect(() => {
    if (record?.status !== 'pending') return;
    const timer = setInterval(() => setRevision((value) => value + 1), 3000);
    return () => clearInterval(timer);
  }, [record?.status]);
  useEffect(() => {
    if (current.data?.status === 'completed') reload();
  }, [current.data?.status, reload]);

  async function create() {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      if (!bill?.orders.length || bill.orders.some((order) => order.status !== 'SERVED')) {
        throw new Error('Tất cả món của bàn phải được phục vụ trước khi thanh toán.');
      }
      const session = await api('/table-sessions/' + table.id + '/current');
      if (session?.status === 'OPEN') {
        await api('/table-sessions/' + table.id + '/checkout', { method: 'POST' });
      }
      const result = await api('/table-payments', {
        method: 'POST',
        headers: { 'Idempotency-Key': crypto.randomUUID() },
        body: { table_id: table.id, method },
      });
      setPayment(result);
      setRevision((value) => value + 1);
      reload();
    } catch (cause) {
      setError(cause.message);
      setRevision((value) => value + 1);
    } finally {
      setBusy(false);
    }
  }

  async function reconcile() {
    if (!record?.id || busy) return;
    setBusy(true);
    setError('');
    try {
      const result = await api('/table-payments/' + record.id + '/reconcile', { method: 'POST' });
      setPayment(result);
      setRevision((value) => value + 1);
      reload();
    } catch (cause) {
      setError(cause.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title={'Thanh toán toàn bàn · ' + table.name} onClose={() => !busy && onClose()}>
      <ErrorLine text={error || setup.error || current.error || invoice.error} />
      {!setup.data && !setup.error && <p>Đang lập hóa đơn bàn…</p>}
      {bill && <>
        <p>{bill.orders.length} đợt gọi món chưa thanh toán</p>
        {bill.orders.map((order) => <div className="item-line" key={order.id}>
          <span>Đơn #{shortId(order.id)} · {order.items.length} dòng món · {order.status}</span>
          <strong>{money(order.subtotal)}</strong>
        </div>)}
        <div className="total"><span>Tổng toàn bàn</span><b>{money(bill.total)}</b></div>
      </>}
      {record?.status === 'completed' ? <>
        <div className="success"><Check /> Đã thu {money(record.amount)} cho toàn bàn.</div>
        {invoice.data && <>
          <h3>Hóa đơn #{shortId(invoice.data.id)}</h3>
          {invoice.data.orders_json.map((order) => <div key={order.id}>
            <b>Đơn #{shortId(order.id)}</b>
            {order.items.map((item) => <div className="item-line" key={item.id}>
              <span>{item.quantity} × {item.product_name}</span>
              <strong>{money(Number(item.unit_price) * item.quantity)}</strong>
            </div>)}
          </div>)}
          <div className="total"><span>Đã thanh toán</span><b>{money(invoice.data.total)}</b></div>
        </>}
      </> : <>
        <label>Phương thức thanh toán</label>
        <div className="method">
          <button aria-pressed={method === 'cash'} disabled={busy}
            onClick={() => setMethod('cash')}><Wallet size={20} /> Tiền mặt</button>
          <button aria-pressed={method === 'vnpay'} disabled={busy || !setup.data?.[1].enabled}
            onClick={() => setMethod('vnpay')}><QrCode size={20} /> VNPAY</button>
        </div>
        {!setup.data?.[1].enabled && setup.data &&
          <p className="muted">VNPAY Sandbox chưa được cấu hình.</p>}
        {record?.status === 'pending' && record.provider === 'vnpay' && <>
          <p role="status">Mã QR cho {money(record.amount)}. Khi tạo mã mới, mã cũ sẽ hết hiệu lực tại quán.</p>
          <p className="muted">Trước khi tạo mã khác hoặc thu tiền mặt, hãy kiểm tra giao dịch hiện tại. Mã cũ vẫn có thể được VNPAY xử lý nếu khách đã quét.</p>
          <figure className="vnpay-checkout-qr">
            <QRCodeSVG value={record.checkout_url} size={280} level="L" marginSize={4}
              role="img" aria-label="QR thanh toán VNPAY cho toàn bàn" />
            <figcaption>Khách quét mã để mở trang VNPAY Sandbox. Kết quả được xác nhận qua IPN.</figcaption>
          </figure>
          <a className="secondary wide" href={record.checkout_url} target="_blank" rel="noopener noreferrer">
            Mở trang thanh toán
          </a>
          <button className="secondary wide" disabled={busy} onClick={reconcile}>
            <RefreshCw size={16} /> Kiểm tra với VNPAY
          </button>
        </>}
        <button className="primary wide" disabled={busy || !setup.data || !bill?.orders.length ||
          bill.orders.some((order) => order.status !== 'SERVED') || (method === 'vnpay' && !setup.data?.[1].enabled)}
          onClick={create}>
          {busy ? 'Đang xử lý…' : method === 'vnpay' ?
            (record?.status === 'pending' ? 'Tạo mã QR VNPAY mới' : 'Tạo mã QR VNPAY') :
            'Xác nhận đã thu tiền mặt'}
        </button>
      </>}
    </Dialog>
  );
}
