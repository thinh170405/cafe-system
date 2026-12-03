import React, { useState } from 'react';
import {
  Armchair,
  LayoutGrid,
  ChevronLeft,
  ArrowRight,
  Plus,
  RefreshCw,
  ReceiptText,
  MapPin,
} from 'lucide-react';
import { api, money, shortId, time } from '../api';
import { useData } from '../hooks';
import { Badge, Empty, ErrorLine } from '../ui';
import { Menu } from './Menu';
import { Order } from './Order';
import { TableCheckout } from './TableCheckout';
import { TableEditor } from '../admin/TableEditor';

export function Floor({ user, tables, revision, reload, notices }) {
  const [editTable, setEditTable] = useState(null);
  const [sessionError, setSessionError] = useState('');
  const [sessionRevision, setSessionRevision] = useState(0);
  const [checkout, setCheckout] = useState(null);
  const [zone, setZone] = useState(''),
    [filter, setFilter] = useState(''),
    [selected, setSelected] = useState('');
  const [view, setView] = useState('floor'),
    [orderId, setOrderId] = useState(''),
    [amend, setAmend] = useState('');
  const list = [...(tables || [])].sort((a, b) =>
    a.name.localeCompare(b.name, 'vi', { numeric: true })
  );
  const filtered = list.filter(
    (t) => (!zone || t.zone === zone) && (!filter || t.status === filter)
  );
  const selectable = view === 'floor' ? filtered : list;
  const table = selectable.find((t) => t.id === selected) || selectable[0];
  const orders = useData(
    table?.id,
    () => api('/orders?table_id=' + table.id),
    revision
  );
  const tableSession = useData(
    table?.id,
    () => api('/table-sessions/' + table.id + '/current'),
    sessionRevision + revision
  );
  const latestTablePayment = useData(
    ['cashier', 'admin', 'manager'].includes(user.role) && table?.id ? table.id : null,
    () => api('/table-payments/tables/' + table.id + '/latest'),
    revision
  );
  async function changeSession(action) {
    setSessionError('');
    try {
      const result = await api('/table-sessions/' + table.id + '/' + action, {
        method: 'POST',
      });
      setSessionRevision((n) => n + 1);
      reload();
    } catch (e) { setSessionError(e.message); }
  }
  async function decide(id, accept) {
    setSessionError('');
    try {
      await api('/orders/' + id + '/decision', {
        method: 'POST', body: { accept },
      });
      reload();
    } catch (e) { setSessionError(e.message); }
  }
  const canOrder = ['cashier', 'waiter', 'manager'].includes(user.role);
  function openOrder(id) {
    setSelected(table.id);
    setOrderId(id);
    setView('order');
    reload();
  }
  function openMenu(id = '') {
    setSelected(table.id);
    setAmend(id);
    setView('menu');
  }
  if (view !== 'floor' && table)
    return (
      <>
        <button className="back" onClick={() => setView('floor')}>
          <ChevronLeft size={17} />
          Sơ đồ bàn
        </button>
        {view === 'menu' ? (
          <Menu
            key={table.id + amend}
            table={table}
            target={amend}
            user={user}
            onOrder={openOrder}
            revision={revision}
          />
        ) : (
          <Order
            key={orderId}
            id={orderId}
            table={table}
            user={user}
            revision={revision}
            reload={reload}
            notices={notices}
            onAdd={() => openMenu(orderId)}
          />
        )}
      </>
    );
  const rows = [...(orders.data || [])].sort((a, b) =>
    b.created_at.localeCompare(a.created_at)
  );
  const ended = (o) => ['PAID', 'CANCELLED', 'REJECTED'].includes(o.status);
  const active = rows.filter((o) => !ended(o));
  const history = rows.filter(ended).slice(0, 6);
  const row = (o) => (
    <button className="order-row" key={o.id} onClick={() => openOrder(o.id)}>
      <div>
        <b>#{shortId(o.id)}</b>
        <small>
          {time(o.created_at)} · {money(o.subtotal)}
        </small>
      </div>
      <Badge value={o.status} />
      <ArrowRight size={16} />
    </button>
  );
  return (
    <>
      <div className="section-head">
        <div>
          <h1>Sơ đồ bàn</h1>
          <p>Chọn bàn để gọi món và theo dõi đơn.</p>
        </div>
        <div className="admin-row-actions">
          {user.role === 'admin' && (
            <button className="primary" onClick={() => setEditTable({})}>
              <Plus size={16} />
              Thêm bàn
            </button>
          )}
          <button className="secondary" onClick={reload}>
            <RefreshCw size={16} />
            Làm mới
          </button>
        </div>
      </div>
      <div className="stats">
        {[
          ['', 'Tổng số bàn', LayoutGrid],
          ['free', 'Bàn trống', Armchair],
          ['occupied', 'Có khách', ReceiptText],
          ['reserved', 'Đặt trước', MapPin],
        ].map(([s, n, Icon]) => (
          <button
            key={n}
            onClick={() => setFilter(s)}
            aria-pressed={filter === s}
            className={
              'stat stat-' + (s || 'all') + (filter === s ? ' selected' : '')
            }
          >
            <span className="stat-icon">
              <Icon size={19} />
            </span>
            <span>
              <small>{n}</small>
              <strong>
                {tables ? list.filter((t) => !s || t.status === s).length : '–'}
              </strong>
            </span>
          </button>
        ))}
      </div>
      <div className="split">
        <section className="panel">
          <div className="panel-head">
            <h2>Khu vực bàn</h2>
            <span className="muted">{filtered.length} bàn</span>
          </div>
          <div className="chips">
            <button aria-pressed={!zone} onClick={() => setZone('')}>
              Tất cả
            </button>
            {[...new Set(list.map((t) => t.zone))].sort().map((z) => (
              <button
                key={z}
                aria-pressed={zone === z}
                onClick={() => setZone(z)}
              >
                {/^khu/i.test(z) ? z : 'Khu ' + z}
              </button>
            ))}
          </div>
          <div className="table-grid">
            {filtered.map((t) => (
              <button
                className={
                  'table-card ' + (t.id === table?.id ? 'current' : '')
                }
                aria-pressed={t.id === table?.id}
                key={t.id}
                onClick={() => setSelected(t.id)}
              >
                <span className={'table-shape ' + t.status} aria-hidden="true">
                  <i />
                  <i />
                  <i />
                  <i />
                </span>
                <b>{t.name}</b>
                <Badge value={t.status} />
              </button>
            ))}
          </div>
          {!filtered.length && (
            <Empty>
              {tables ? 'Không có bàn khớp bộ lọc.' : 'Đang tải sơ đồ bàn…'}
            </Empty>
          )}
        </section>
        <aside className="panel side-detail">
          <div className="panel-head">
            <h2>{table?.name || 'Chi tiết bàn'}</h2>
            {table && <Badge value={table.status} />}
          </div>
          {table && (
            <>
              {['waiter', 'cashier', 'manager', 'admin'].includes(user.role) && (
                <div className="session-controls">
                  <h3>QR của bàn</h3>
                  <img src={'/api/table-qr/' + table.id + '.svg'} alt={'QR gọi món của ' + table.name}
                    style={{ width: 180, maxWidth: '100%' }} />
                  <p>Khách quét QR để xem thực đơn và gửi yêu cầu gọi món.</p>
                  <a href={'/api/table-qr/' + table.id + '.svg'}
                    download={table.name + '-qr.svg'}>Tải QR cố định để in</a>
                  {tableSession.data?.status === 'CHECKOUT' &&
                    <p className="muted">Bàn đang thanh toán, tạm ngừng nhận món qua QR.</p>}
                  {tableSession.data && <button className="secondary wide"
                    onClick={() => changeSession('close')}>Đóng phiên bàn</button>}
                  <ErrorLine text={sessionError || tableSession.error} />
                </div>
              )}
              {canOrder && (
                <button
                  className="primary wide"
                  disabled={table.status === 'reserved'}
                  onClick={() => openMenu()}
                >
                  <Plus size={17} />
                  Gọi món
                </button>
              )}
              {['cashier', 'admin', 'manager'].includes(user.role) &&
                active.some((order) => order.status === 'SERVED') && (
                  <button className="primary wide" onClick={() => setCheckout({ tableId: table.id, payment: null })}>
                    <ReceiptText size={17} /> Thanh toán toàn bàn
                  </button>
                )}
              {latestTablePayment.data && ['cashier', 'admin', 'manager'].includes(user.role) && (
                <button className="secondary wide" onClick={() => setCheckout({ tableId: table.id, payment: latestTablePayment.data })}>
                  <ReceiptText size={17} /> Xem hóa đơn bàn gần nhất
                </button>
              )}
              <h3>Đơn tại bàn</h3>
              {active.filter((o) => o.status === 'AWAITING_APPROVAL').map((o) => (
                <div className="panel" key={'approval-' + o.id}>
                  <b>Khách yêu cầu #{shortId(o.id)} · {money(o.subtotal)}</b>
                  <div className="admin-row-actions">
                    <button className="primary" onClick={() => decide(o.id, true)}>Xác nhận</button>
                    <button className="secondary" onClick={() => decide(o.id, false)}>Từ chối</button>
                  </div>
                </div>
              ))}
              {user.role === 'admin' && (
                <button
                  className="secondary"
                  onClick={() => setEditTable(table)}
                >
                  Chỉnh sửa bàn
                </button>
              )}
              <ErrorLine text={orders.error} />
              {!orders.data && !orders.error ? (
                <p className="muted">Đang tải đơn…</p>
              ) : active.length ? (
                active.map(row)
              ) : (
                <Empty>Bàn chưa có đơn đang mở.</Empty>
              )}
              {history.length > 0 && (
                <details>
                  <summary>Đơn đã kết thúc gần đây</summary>
                  {history.map(row)}
                </details>
              )}
            </>
          )}
        </aside>
      </div>
      {editTable && user.role === 'admin' && (
        <TableEditor
          table={editTable}
          onClose={() => setEditTable(null)}
          onDone={(row) => {
            setSelected(row.id);
            setZone('');
            setFilter('');
            setEditTable(null);
            reload();
          }}
        />
      )}
      {checkout && table?.id === checkout.tableId && (
        <TableCheckout table={table} initialPayment={checkout.payment}
          onClose={() => setCheckout(null)} reload={reload} />
      )}
    </>
  );
}
