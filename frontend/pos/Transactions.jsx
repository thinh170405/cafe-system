import React, { useState } from 'react';
import {
  Banknote,
  Wallet,
  QrCode,
  RefreshCw,
  ReceiptText,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { api, money, shortId } from '../api';
import { useData } from '../hooks';
import { Dialog, Empty, ErrorLine } from '../ui';
import { Invoice } from './Invoice';

const pageSize = 20;
const zone = 'Asia/Ho_Chi_Minh';
const localDay = new Intl.DateTimeFormat('sv-SE', {
  timeZone: zone,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});
const localTime = new Intl.DateTimeFormat('vi-VN', {
  timeZone: zone,
  dateStyle: 'short',
  timeStyle: 'short',
});
const statuses = {
  completed: 'Thành công',
  pending: 'Đang chờ',
  failed: 'Thất bại',
};

function TableInvoice({ paymentId, onClose, revision }) {
  const { data, error } = useData(paymentId, () => api('/table-invoices/' + paymentId), revision);
  return <Dialog title="Hóa đơn toàn bàn" onClose={onClose}>
    <ErrorLine text={error} />
    {!data && !error && <p>Đang đọc hóa đơn…</p>}
    {data && <>
      <p>Hóa đơn #{shortId(data.id)} · {data.orders_json.length} đợt gọi món</p>
      {data.orders_json.map((order) => <div key={order.id}>
        <b>Đơn #{shortId(order.id)}</b>
        {order.items.map((item) => <div className="item-line" key={item.id}>
          <span>{item.quantity} × {item.product_name}</span>
          <strong>{money(Number(item.unit_price) * item.quantity)}</strong>
        </div>)}
      </div>)}
      <div className="total"><span>Tổng đã thu</span><b>{money(data.total)}</b></div>
    </>}
  </Dialog>;
}

export function Transactions({ user, revision, reload }) {
  const [period, setPeriod] = useState('today');
  const [chosenDay, setChosenDay] = useState(() => localDay.format(new Date()));
  const [page, setPage] = useState(1);
  const [orderId, setOrderId] = useState(null);
  const [tablePaymentId, setTablePaymentId] = useState(null);
  const day = period === 'today' ? localDay.format(new Date()) : chosenDay;
  const query = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (period !== 'all') query.set('day', day);
  const path = '/payments?' + query;
  const { data, error } = useData(path, () => api(path), revision);
  const pageCount = data
    ? Math.max(1, Math.ceil(data.total_count / pageSize))
    : 1;

  function changePeriod(next) {
    setPage(1);
    setPeriod(next);
  }
  return (
    <>
      <div className="section-head">
        <div>
          <h1>Lịch sử giao dịch</h1>
          <p>
            {user.role === 'admin'
              ? 'Các giao dịch của toàn quán.'
              : 'Các giao dịch do bạn thu tại quầy.'}{' '}
            Số tiền đã thu được ghi nhận khi lập hóa đơn.
          </p>
        </div>
        <button className="secondary" onClick={reload}>
          <RefreshCw size={16} />
          Làm mới
        </button>
      </div>
      <div className="history-period">
        <div className="chips" aria-label="Kỳ giao dịch">
          {[
            ['today', 'Hôm nay'],
            ['date', 'Chọn ngày'],
            ['all', 'Toàn bộ'],
          ].map(([value, label]) => (
            <button
              key={value}
              aria-pressed={period === value}
              onClick={() => changePeriod(value)}
            >
              {label}
            </button>
          ))}
        </div>
        {period === 'date' && (
          <label>
            Ngày giao dịch{' '}
            <input
              type="date"
              value={chosenDay}
              onChange={(e) => {
                if (e.target.value) {
                  setChosenDay(e.target.value);
                  setPage(1);
                }
              }}
            />
          </label>
        )}
      </div>
      <div className="history-totals">
        {[
          ['Tổng đã thu', 'total_received', Wallet],
          ['Tiền mặt', 'cash_received', Banknote],
          ['Thanh toán QR', 'qr_received', QrCode],
        ].map(([label, key, Icon]) => (
          <div key={key} className="stat">
            <span className="stat-icon">
              <Icon size={20} />
            </span>
            <div>
              <small>{label}</small>
              <strong>{data ? money(data[key]) : '—'}</strong>
            </div>
          </div>
        ))}
      </div>
      <section className="panel">
        <div className="panel-head">
          <h2>Danh sách giao dịch</h2>
          {data && <span className="muted">{data.total_count} giao dịch</span>}
        </div>
        <ErrorLine text={error} />
        {!data && !error && <p role="status">Đang tải giao dịch…</p>}
        {data?.items.length > 0 && (
          <div
            className="ledger-scroll"
            tabIndex={0}
            aria-label="Bảng giao dịch"
          >
            <table className="ledger">
              <thead>
                <tr>
                  <th>Giao dịch / Bàn hoặc đơn</th>
                  <th>Giờ Việt Nam</th>
                  <th>Phương thức</th>
                  <th>Trạng thái</th>
                  <th className="amount">Số tiền</th>
                  <th>Hóa đơn</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <b title={row.id}>#{shortId(row.id)}</b>
                      <small title={row.table_id || row.order_id}>
                        {row.table_id ? 'Bàn #' + shortId(row.table_id) + ' · ' + row.order_count + ' đợt' :
                          'Đơn #' + shortId(row.order_id)}
                      </small>
                    </td>
                    <td>{localTime.format(new Date(row.recorded_at))}</td>
                    <td>
                      {row.method === 'cash'
                        ? 'Tiền mặt'
                        : row.provider === 'vnpay'
                          ? 'VNPAY Sandbox'
                          : 'QR giả lập'}
                    </td>
                    <td>
                      <span className={'badge ledger-' + row.status}>
                        <i />
                        {statuses[row.status]}
                      </span>
                    </td>
                    <td className="amount">{money(row.amount)}</td>
                    <td>
                      {row.status === 'completed' ? (
                        <button
                          className="icon"
                          aria-label={'Xem hóa đơn ' + shortId(row.table_id || row.order_id)}
                          title="Xem hóa đơn"
                          onClick={() => row.table_id ? setTablePaymentId(row.id) : setOrderId(row.order_id)}
                        >
                          <ReceiptText size={18} />
                        </button>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && !data.items.length && (
          <Empty>
            {data.total_count
              ? 'Trang này không còn giao dịch.'
              : 'Chưa có giao dịch trong khoảng thời gian này.'}
          </Empty>
        )}
        {data && (pageCount > 1 || page > 1) && (
          <div className="ledger-pages">
            <button
              className="secondary"
              disabled={page === 1}
              onClick={() =>
                setPage(Math.max(1, Math.min(page - 1, pageCount)))
              }
            >
              <ChevronLeft size={16} />
              Trang trước
            </button>
            <span>
              Trang {page} / {pageCount}
            </span>
            <button
              className="secondary"
              disabled={page >= pageCount}
              onClick={() => setPage(page + 1)}
            >
              Trang sau
              <ChevronRight size={16} />
            </button>
          </div>
        )}
      </section>
      {orderId && (
        <Invoice
          orderId={orderId}
          revision={revision}
          onClose={() => setOrderId(null)}
        />
      )}
      {tablePaymentId && <TableInvoice paymentId={tablePaymentId} revision={revision}
        onClose={() => setTablePaymentId(null)} />}
    </>
  );
}
