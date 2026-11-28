import React, { cloneElement, useId, useRef, useState } from 'react';
import { Plus, Search } from 'lucide-react';
import { Dialog, Empty, ErrorLine } from '../ui';

export function AdminHeader({ title, description, action, onAction }) {
  return (
    <div className="section-head admin-head">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action && (
        <button className="primary" onClick={onAction}>
          <Plus size={17} />
          {action}
        </button>
      )}
    </div>
  );
}
export function SearchBox({ value, onChange, label }) {
  return (
    <div className="input-icon admin-search">
      <Search size={18} />
      <input
        type="search"
        aria-label={label}
        placeholder={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}
export function matches(query, ...values) {
  const fold = (value) =>
    String(value ?? '')
      .normalize('NFD')
      .replace(/\p{M}/gu, '')
      .replace(/[đĐ]/g, 'd')
      .toLowerCase()
      .trim();
  return values.some((value) => fold(value).includes(fold(query)));
}
export function DataList({ request, empty, children, onRetry }) {
  if (request.error)
    return (
      <>
        <ErrorLine text={request.error} />
        <button className="secondary" onClick={onRetry}>
          Tải lại
        </button>
      </>
    );
  if (!request.data) return <p role="status">Đang tải dữ liệu…</p>;
  return empty ? <Empty>Không có kết quả phù hợp.</Empty> : children;
}
export function Field({ label, children }) {
  const id = useId();
  return (
    <div className="admin-field">
      <label htmlFor={id}>{label}</label>
      {cloneElement(children, { id })}
    </div>
  );
}
export function EditDialog({
  title,
  submit = 'Lưu thay đổi',
  onSave,
  onDone,
  onClose,
  danger = false,
  children,
  disabled = false,
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const sending = useRef(false);
  function close() {
    if (!sending.current) onClose();
  }
  async function save(e) {
    e.preventDefault();
    if (sending.current || disabled) return;
    const fields = new FormData(e.currentTarget);
    sending.current = true;
    setBusy(true);
    setError('');
    try {
      const result = await onSave(fields);
      onDone(result);
    } catch (e) {
      setError(e.message);
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }
  return (
    <Dialog title={title} onClose={close}>
      <form className="admin-form" onSubmit={save}>
        <fieldset disabled={busy}>{children}</fieldset>
        <ErrorLine text={error} />
        <div className="admin-actions">
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={close}
          >
            Đóng
          </button>
          <button
            type="submit"
            className={danger ? 'danger' : 'primary'}
            disabled={busy || disabled}
          >
            {busy ? 'Đang lưu…' : submit}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
export function textField(fields, key) {
  const value = String(fields.get(key) ?? '').trim();
  if (!value) throw new Error('Vui lòng điền đầy đủ các trường bắt buộc.');
  return value;
}
export function Status({ on, yes, no }) {
  return (
    <span className={'badge ' + (on ? 'admin-on' : 'admin-off')}>
      <i />
      {on ? yes : no}
    </span>
  );
}
