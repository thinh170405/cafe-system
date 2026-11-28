import React, { useEffect, useRef, useState } from 'react';
import {
  Coffee,
  CircleAlert,
  X,
  Inbox,
  Eye,
  EyeOff,
  UserRound,
  LockKeyhole,
  ShieldCheck,
  ArrowRight,
  Wallet,
  Utensils,
  CalendarDays,
} from 'lucide-react';
import { login, states } from './api';

export function Brand() {
  return (
    <div className="brand">
      <span className="brand-icon">
        <Coffee size={22} />
      </span>
      <span>Nếp Café</span>
    </div>
  );
}
export function Badge({ value }) {
  return (
    <span className={'badge b-' + value}>
      <i />
      {states[value] || value}
    </span>
  );
}
export function ErrorLine({ text }) {
  return text ? (
    <div className="error" role="alert">
      <CircleAlert size={17} />
      <span>{text}</span>
    </div>
  ) : null;
}
export function Empty({ children }) {
  return (
    <div className="empty">
      <Inbox size={25} />
      <p>{children}</p>
    </div>
  );
}
export function Dialog({ title, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      aria-label={title}
    >
      <div className="dialog-head">
        <h2>{title}</h2>
        <button className="icon" aria-label="Đóng" onClick={onClose}>
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
const dateFormat = new Intl.DateTimeFormat('vi-VN', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  timeZone: 'Asia/Ho_Chi_Minh',
});
const clockFormat = new Intl.DateTimeFormat('vi-VN', {
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'Asia/Ho_Chi_Minh',
});
export function Login({ onLogin }) {
  const [username, setName] = useState(''),
    [password, setPass] = useState(''),
    [show, setShow] = useState(false),
    [pending, setPending] = useState(false),
    [error, setError] = useState(''),
    [now, setNow] = useState(() => new Date());
  const passRef = useRef(null);
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 15000);
    return () => clearInterval(t);
  }, []);
  async function enter(e) {
    e.preventDefault();
    if (pending) return;
    setPending(true);
    setError('');
    try {
      onLogin(await login(username.trim(), password));
    } catch (err) {
      setError(
        err.status === 401
          ? 'Tên đăng nhập hoặc mật khẩu chưa đúng.'
          : err.message
      );
    } finally {
      setPending(false);
    }
  }
  return (
    <main className="login">
      <section className="login-photo" aria-label="Quầy cà phê">
        <Brand />
        <div className="clock">
          <span>
            <CalendarDays size={17} />
            {dateFormat.format(now)}
          </span>
          <strong>{clockFormat.format(now)}</strong>
          <small>Giờ tại quán · Việt Nam</small>
        </div>
      </section>
      <section className="login-side">
        <div className="login-form">
          <div className="login-symbol">
            <Coffee size={26} />
          </div>
          <h1>Đăng nhập</h1>
          <p className="lead">Truy cập quầy làm việc của bạn tại Nếp Café.</p>
          <form onSubmit={enter}>
            <label htmlFor="username">Tên đăng nhập</label>
            <div className="input-icon">
              <UserRound />
              <input
                id="username"
                autoComplete="username"
                required
                placeholder="Nhập tên đăng nhập"
                value={username}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <label htmlFor="password">Mật khẩu</label>
            <div className="input-icon">
              <LockKeyhole />
              <input
                id="password"
                ref={passRef}
                autoComplete="current-password"
                type={show ? 'text' : 'password'}
                required
                placeholder="Nhập mật khẩu"
                value={password}
                onChange={(e) => setPass(e.target.value)}
              />
              <button
                aria-label={show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                type="button"
                className="icon"
                onClick={() => setShow(!show)}
              >
                {show ? <EyeOff /> : <Eye />}
              </button>
            </div>
            <ErrorLine text={error} />
            <button className="primary wide" disabled={pending}>
              {pending ? 'Đang đăng nhập…' : 'Vào quầy làm việc'}
              <ArrowRight size={18} />
            </button>
          </form>
          <div className="demo">
            <span>Tài khoản demo</span>
            <div>
              {[
                ['cashier1', 'Thu ngân', Wallet],
                ['waiter1', 'Phục vụ', Utensils],
                ['barista1', 'Pha chế', Coffee],
                ['admin', 'Quản trị', ShieldCheck],
              ].map(([id, label, Icon]) => (
                <button
                  key={id}
                  className={username === id ? 'chosen' : ''}
                  onClick={() => {
                    setName(id);
                    setError('');
                    passRef.current.focus();
                  }}
                >
                  <Icon size={15} />
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
