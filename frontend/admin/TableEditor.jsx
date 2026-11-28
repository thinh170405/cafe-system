import React from 'react';
import { api, states } from '../api';
import { EditDialog, Field, textField } from './Controls';

export function TableEditor({ table, onClose, onDone }) {
  async function save(fields) {
    const body = {
      name: textField(fields, 'name'),
      zone: textField(fields, 'zone'),
      status: textField(fields, 'status'),
    };
    if (!table.id) return api('/tables', { method: 'POST', body });
    const changes = Object.fromEntries(
      Object.entries(body).filter(([field, value]) => value !== table[field])
    );
    return Object.keys(changes).length
      ? api('/tables/' + table.id, { method: 'PATCH', body: changes })
      : table;
  }
  return (
    <EditDialog
      title={table.id ? 'Chỉnh sửa bàn' : 'Thêm bàn'}
      submit={table.id ? 'Lưu thay đổi' : 'Tạo bàn'}
      onSave={save}
      onClose={onClose}
      onDone={onDone}
    >
      <Field label="Tên bàn">
        <input name="name" defaultValue={table.name} required maxLength={100} />
      </Field>
      <Field label="Khu vực">
        <input name="zone" defaultValue={table.zone} required maxLength={100} />
      </Field>
      <Field label="Trạng thái bàn">
        <select name="status" defaultValue={table.status || 'free'}>
          {['free', 'occupied', 'reserved'].map((v) => (
            <option key={v} value={v}>
              {states[v]}
            </option>
          ))}
        </select>
      </Field>
    </EditDialog>
  );
}
