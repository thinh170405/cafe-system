import React, { useState } from 'react';
import { Pencil } from 'lucide-react';
import { api, roleNames } from '../api';
import { useData } from '../hooks';
import {
  AdminHeader,
  DataList,
  EditDialog,
  Field,
  SearchBox,
  Status,
  matches,
  textField,
} from './Controls';

export function Staff({ user, logout }) {
  const [revision, setRevision] = useState(0),
    [query, setQuery] = useState(''),
    [role, setRole] = useState(''),
    [edit, setEdit] = useState(null),
    [notice, setNotice] = useState('');
  const users = useData('admin-users-' + revision, () => api('/users'));
  const rows = (users.data || []).filter(
    (u) => (!role || u.role === role) && matches(query, u.username, u.full_name)
  );
  function refresh() {
    setRevision((n) => n + 1);
  }
  async function save(fields) {
    const nextRole = String(fields.get('role'));
    if (!edit.id) {
      const password = String(fields.get('password'));
      if (new TextEncoder().encode(password).length > 72)
        throw new Error('Mật khẩu vượt giới hạn 72 byte.');
      return api('/users', {
        method: 'POST',
        body: {
          username: textField(fields, 'username'),
          full_name: textField(fields, 'full_name'),
          password,
          role: nextRole,
        },
      });
    }
    const patch = {};
    if (nextRole !== edit.role) patch.role = nextRole;
    const active = fields.get('active') === 'yes';
    if (active !== edit.is_active) patch.is_active = active;
    return Object.keys(patch).length
      ? api('/users/' + edit.id, { method: 'PATCH', body: patch })
      : edit;
  }
  function done(saved) {
    if (
      saved.id === user.id &&
      (saved.role !== user.role || !saved.is_active)
    ) {
      logout();
      return;
    }
    setNotice('Đã lưu tài khoản ' + saved.username + '.');
    setEdit(null);
    refresh();
  }
  return (
    <section className="admin-page">
      <AdminHeader
        title="Nhân viên"
        description="Quản lý tài khoản, vai trò và quyền truy cập của nhân viên."
        action="Thêm nhân viên"
        onAction={() => setEdit({})}
      />
      <div className="panel">
        <div className="admin-tools">
          <SearchBox label="Tìm nhân viên" value={query} onChange={setQuery} />
          <select
            aria-label="Lọc theo vai trò"
            value={role}
            onChange={(e) => setRole(e.target.value)}
          >
            <option value="">Tất cả vai trò</option>
            {Object.entries(roleNames).map(([v, n]) => (
              <option key={v} value={v}>
                {n}
              </option>
            ))}
          </select>
        </div>
        <p className="admin-feedback" role="status">
          {notice}
        </p>
        <DataList request={users} empty={!rows.length} onRetry={refresh}>
          <div className="admin-list">
            {rows.map((u) => (
              <article className="admin-row" key={u.id}>
                <span className="avatar">
                  {u.full_name.slice(0, 1).toUpperCase()}
                </span>
                <div className="admin-name">
                  <b>{u.full_name}</b>
                  <small>
                    {u.username} · {roleNames[u.role]}
                  </small>
                </div>
                <Status on={u.is_active} yes="Hoạt động" no="Đã khóa" />
                <button
                  className="icon"
                  aria-label={'Chỉnh sửa ' + u.username}
                  onClick={() => setEdit(u)}
                >
                  <Pencil size={17} />
                </button>
              </article>
            ))}
          </div>
        </DataList>
      </div>
      {edit && (
        <EditDialog
          title={
            edit.id ? 'Chỉnh tài khoản ' + edit.username : 'Thêm nhân viên'
          }
          submit={edit.id ? 'Lưu thay đổi' : 'Tạo tài khoản'}
          onSave={save}
          onDone={done}
          onClose={() => setEdit(null)}
        >
          {edit.id ? (
            <p>
              {edit.full_name} · {edit.username}
            </p>
          ) : (
            <>
              <Field label="Họ và tên">
                <input name="full_name" required maxLength={200} />
              </Field>
              <Field label="Tên đăng nhập">
                <input
                  name="username"
                  required
                  maxLength={100}
                  autoComplete="off"
                  autoCapitalize="none"
                />
              </Field>
              <Field label="Mật khẩu ban đầu">
                <input
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  maxLength={72}
                  required
                />
              </Field>
            </>
          )}
          <Field label="Vai trò">
            <select name="role" defaultValue={edit.role || 'waiter'}>
              {Object.entries(roleNames).map(([v, n]) => (
                <option key={v} value={v}>
                  {n}
                </option>
              ))}
            </select>
          </Field>
          {edit.id && (
            <Field label="Trạng thái tài khoản">
              <select
                name="active"
                defaultValue={edit.is_active ? 'yes' : 'no'}
              >
                <option value="yes">Hoạt động</option>
                <option value="no">Đã khóa</option>
              </select>
            </Field>
          )}
          {edit.id === user.id && (
            <small>
              Thay đổi quyền hoặc khóa tài khoản đang dùng sẽ kết thúc phiên
              này.
            </small>
          )}
        </EditDialog>
      )}
    </section>
  );
}
