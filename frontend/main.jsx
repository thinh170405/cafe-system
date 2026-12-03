import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  LayoutGrid,
  Bell,
  Coffee,
  LogOut,
  ChevronRight,
  ReceiptText,
  BookOpen,
  Users,
  Package,
  ChartNoAxesCombined,
} from 'lucide-react';
import '@fontsource/be-vietnam-pro/vietnamese-400.css';
import '@fontsource/be-vietnam-pro/latin-400.css';
import '@fontsource/be-vietnam-pro/vietnamese-600.css';
import '@fontsource/be-vietnam-pro/latin-600.css';
import '@fontsource/playfair-display/vietnamese-600.css';
import '@fontsource/playfair-display/latin-600.css';
import './style.css';
import { api, session, setSession, roleNames, time } from './api';
import { useData, useFeed } from './hooks';
import { Brand, Login, Empty, ErrorLine } from './ui';
import { Floor } from './pos/Floor';
import { Transactions } from './pos/Transactions';
import { Bar } from './bar/Bar';
import { Catalog } from './admin/Catalog';
import { Staff } from './admin/Staff';
import { Inventory } from './admin/Inventory';
import { Guest } from './guest/Guest';
import { Reports } from './admin/Reports';
import { isFixtureTable } from './demoData';
import './admin/admin.css';

function Workspace({ user, logout }) {
  const isBar = user.role === 'barista';
  const canViewHistory = ['cashier', 'admin'].includes(user.role);
  const isAdmin = user.role === 'admin';
  const canManage = ['admin', 'manager'].includes(user.role);
  const [page, setPage] = useState(canManage ? 'catalog' : 'work');
  const { revision, reload, notices, live } = useFeed(isBar ? 'bar' : 'floor');
  const tables = useData('tables', () => api('/tables'), revision);
  const visibleTables = tables.data?.filter((table) => !isFixtureTable(table));
  const name = isBar ? 'Quầy pha chế' : 'Sơ đồ bàn';
  const WorkIcon = isBar ? Coffee : LayoutGrid;
  return (
    <div className="workspace">
      <aside className={'sidebar' + (canManage ? ' admin-sidebar' : '')}>
        <Brand />
        <nav aria-label="Điều hướng">
          {canManage &&
            [
              ['catalog', 'Quản lý món', BookOpen],
              ...(isAdmin ? [['staff', 'Nhân viên', Users]] : []),
              ['stock', 'Kho', Package],
              ['reports', 'Báo cáo', ChartNoAxesCombined],
            ].map(([key, label, Icon]) => (
              <button
                key={key}
                aria-current={page === key ? 'page' : undefined}
                className={page === key ? 'active' : ''}
                onClick={() => setPage(key)}
              >
                <Icon />
                {label}
              </button>
            ))}
          <button
            className={page === 'work' ? 'active' : ''}
            onClick={() => setPage('work')}
          >
            <WorkIcon />
            {name}
          </button>
          {canViewHistory && (
            <button
              className={page === 'transactions' ? 'active' : ''}
              onClick={() => setPage('transactions')}
            >
              <ReceiptText />
              Giao dịch
            </button>
          )}
          <button
            className={page === 'notes' ? 'active' : ''}
            onClick={() => setPage('notes')}
          >
            <Bell />
            Thông báo
          </button>
        </nav>
        <button className="logout" onClick={logout}>
          <LogOut size={18} />
          Đăng xuất
        </button>
      </aside>
      <div className="workbody">
        <header className="topbar">
          <div className="crumb">
            Quầy làm việc <ChevronRight size={14} />{' '}
            <strong>
              {
                {
                  notes: 'Thông báo',
                  transactions: 'Lịch sử giao dịch',
                  work: name,
                  catalog: 'Quản lý món',
                  staff: 'Nhân viên',
                  stock: 'Kho nguyên liệu',
                  reports: 'Báo cáo',
                }[page]
              }
            </strong>
          </div>
          <div className="account">
            <span className={'connection ' + (live ? 'online' : '')}>
              <i />
              {live ? 'Trực tuyến' : 'Đang kết nối'}
            </span>
            <span className="avatar">
              {user.full_name?.trim().slice(0, 1) || user.username[0]}
            </span>
            <div>
              <b>{user.full_name || user.username}</b>
              <small>{roleNames[user.role]}</small>
            </div>
          </div>
        </header>
        <main className="content">
          {canManage && page === 'catalog' && <Catalog />}
          {isAdmin && page === 'staff' && <Staff user={user} logout={logout} />}
          {canManage && page === 'stock' && (
            <Inventory revision={revision} reload={reload} />
          )}
          {canManage && page === 'reports' && <Reports />}
          {page === 'work' && <ErrorLine text={tables.error} />}
          <div hidden={page !== 'work'}>
            {isBar ? (
              <Bar
                tables={visibleTables || []}
                revision={revision}
                reload={reload}
              />
            ) : (
              <Floor
                user={user}
                tables={visibleTables}
                revision={revision}
                reload={reload}
                notices={notices}
              />
            )}
          </div>
          {page === 'notes' && (
            <>
              <div className="section-head">
                <div>
                  <h1>Thông báo</h1>
                  <p>
                    Cập nhật gần nhất từ{' '}
                    {isBar ? 'quầy pha chế' : 'sàn phục vụ'}.
                  </p>
                </div>
              </div>
              <div className="panel">
                {notices.length ? (
                  notices.map((n) => (
                    <div className="notice" key={n.event_id}>
                      <Bell size={18} />
                      <div>
                        <b>{n.message}</b>
                        <small>
                          {new Date(n.occurred_at).toLocaleDateString('vi-VN')}{' '}
                          · {time(n.occurred_at)}
                        </small>
                      </div>
                    </div>
                  ))
                ) : (
                  <Empty>Chưa có thông báo trong kênh này.</Empty>
                )}
              </div>
            </>
          )}
          {page === 'transactions' && canViewHistory && (
            <Transactions user={user} revision={revision} reload={reload} />
          )}
        </main>
      </div>
    </div>
  );
}
function App() {
  const guestTableId = /^\/table\/([0-9a-fA-F-]{36})\/?$/.exec(window.location.pathname)?.[1];
  const [user, setUser] = useState(null),
    [starting, setStarting] = useState(!!session()),
    [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    const reset = () => {
      setUser(null);
      setStarting(false);
      setError('');
    };
    window.addEventListener('signed-out', reset);
    if (session())
      api('/auth/me')
        .then((u) => {
          if (active) setUser(u);
        })
        .catch((e) => {
          if (active && session()) setError(e.message);
        })
        .finally(() => {
          if (active) setStarting(false);
        });
    return () => {
      active = false;
      window.removeEventListener('signed-out', reset);
    };
  }, []);
  useEffect(() => {
    document.title = user
      ? roleNames[user.role] + ' · Nếp Café'
      : 'Nếp Café · Đăng nhập';
    if (user)
      window.history.replaceState(
        null,
        '',
        user.role === 'barista' ? '/bar' : '/pos'
      );
  }, [user]);
  if (guestTableId) return <Guest tableId={guestTableId} />;
  if (starting)
    return (
      <div className="boot">
        <Brand />
        <p>Đang mở quầy…</p>
      </div>
    );
  return user ? (
    <Workspace
      key={user.id}
      user={user}
      logout={() => {
        api('/auth/logout', { method: 'POST' }).catch(() => {});
        setSession(null);
        setUser(null);
        history.replaceState(null, '', '/');
      }}
    />
  ) : (
    <>
      <ErrorLine text={error} />
      <Login
        onLogin={(u) => {
          setError('');
          setUser(u);
        }}
      />
    </>
  );
}
createRoot(document.getElementById('root')).render(<App />);
