import React, { useState } from 'react';
import { api, money } from '../api';
import { useData } from '../hooks';
import { ErrorLine } from '../ui';

const today = () => new Date().toLocaleDateString('sv-SE');

export function Reports() {
  const [start, setStart] = useState(today());
  const [end, setEnd] = useState(today());
  const [revision, reload] = useState(0);
  const report = useData(
    start + end,
    () => api('/reports/overview?start=' + start + '&end=' + end),
    revision
  );
  const data = report.data;
  return <>
    <div className="section-head"><div><h1>Báo cáo doanh thu</h1>
      <p>Số liệu cập nhật từ giao dịch thanh toán thành công.</p></div></div>
    <div className="panel">
      <label>Từ ngày <input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
      <label>Đến ngày <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
      <button className="secondary" onClick={() => reload((n) => n + 1)}>Làm mới</button>
      <ErrorLine text={report.error} />
    </div>
    {data && <>
      <div className="stats">
        <div className="stat"><small>Doanh thu thực thu</small><strong>{money(data.revenue)}</strong></div>
        <div className="stat"><small>Đơn đã thanh toán</small><strong>{data.paid_orders}</strong></div>
        <div className="stat"><small>Giá trị trung bình</small><strong>{money(data.average_order_value)}</strong></div>
        <div className="stat"><small>Đơn hủy/từ chối</small><strong>{data.cancelled_orders}</strong></div>
      </div>
      <div className="panel"><h2>Theo ngày</h2>
        {data.daily.map((d) => <p key={d.day}>{d.day} · {d.paid_orders} đơn · {money(d.revenue)}</p>)}
      </div>
      <div className="panel"><h2>Phương thức thanh toán</h2>
        {data.payment_methods.map((m) => <p key={m.payment_method}>{m.payment_method} · {money(m.revenue)}</p>)}
      </div>
      <div className="panel"><h2>Món bán chạy</h2>
        {data.top_products.map((p) => <p key={p.product_name}>{p.product_name} · {p.quantity}</p>)}
      </div>
      <div className="panel"><h2>Nguồn đơn đã thanh toán</h2>
        {data.sources.map((s) => <p key={s.source}>{s.source === 'QR' ? 'Khách QR' : 'Nhân viên'} · {s.paid_orders} đơn · {money(s.revenue)}</p>)}
      </div>
    </>}
  </>;
}
