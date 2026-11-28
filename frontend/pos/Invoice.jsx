import React from 'react';
import { api, money, shortId } from '../api';
import { useData } from '../hooks';
import { Dialog, ErrorLine } from '../ui';

export function Invoice({ orderId, tableName, onClose, revision }) {
  const { data, error } = useData(
    orderId,
    () => api('/invoices/' + orderId),
    revision
  );
  return (
    <Dialog title="Hóa đơn" onClose={onClose}>
      <ErrorLine text={error} />
      {data ? (
        <>
          <p>
            {tableName ? tableName + ' · ' : ''}#{shortId(data.id)} ·{' '}
            {new Date(data.issued_at).toLocaleString('vi-VN', {
              timeZone: 'Asia/Ho_Chi_Minh',
            })}
          </p>
          {data.items_json.map((item, index) => (
            <div className="item-line" key={item.id || index}>
              <b>
                {item.quantity} × {item.product_name}
              </b>
              <strong>{money(item.unit_price * item.quantity)}</strong>
            </div>
          ))}
          <div className="total">
            <b>Tổng thanh toán</b>
            <b>{money(data.total)}</b>
          </div>
        </>
      ) : (
        !error && <p>Đang đọc hóa đơn…</p>
      )}
    </Dialog>
  );
}
