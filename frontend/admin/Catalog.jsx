import React, { useRef, useState } from 'react';
import { Pencil, Plus, Trash2 } from 'lucide-react';
import { api, money } from '../api';
import { useData } from '../hooks';
import { ProductPhoto } from '../pos/ProductPhoto';
import demoPhotos from '../pos/demoPhotos.json';
import { visibleCatalog } from '../demoData';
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

function ProductEditor({ product, categories, onDone, onClose }) {
  const [photo, setPhoto] = useState(product.image_url || '');
  const [options, setOptions] = useState(
    (product.options || []).map((o) => ({ ...o, key: o.id }))
  );
  const next = useRef(0);
  function change(key, field, value) {
    setOptions((old) =>
      old.map((o) => (o.key === key ? { ...o, [field]: value } : o))
    );
  }
  async function save(f) {
    const image = String(f.get('image_url')).trim();
    if (image && !(/^https?:\/\//i.test(image) || /^\/(?!\/)/.test(image)))
      throw new Error(
        'Ảnh cần là địa chỉ HTTP(S) hoặc đường dẫn bắt đầu bằng /.'
      );
    const body = {
      category_id: textField(f, 'category_id'),
      name: textField(f, 'name'),
      description: String(f.get('description')).trim() || null,
      image_url: image || null,
      base_price: textField(f, 'base_price'),
      is_available: f.has('available'),
      options: options.map((o) => {
        const name = o.name.trim();
        if (!name) throw new Error('Nhập tên cho từng tùy chọn.');
        return { type: o.type, name, extra_price: o.extra_price };
      }),
    };
    return api('/menu/products' + (product.id ? '/' + product.id : ''), {
      method: product.id ? 'PUT' : 'POST',
      body,
    });
  }
  return (
    <EditDialog
      title={product.id ? 'Chỉnh sửa món' : 'Thêm món'}
      onDone={onDone}
      onClose={onClose}
      onSave={save}
      submit={product.id ? 'Lưu thay đổi' : 'Tạo món'}
    >
      <Field label="Tên món">
        <input
          name="name"
          required
          maxLength={160}
          defaultValue={product.name}
        />
      </Field>
      <div className="admin-pair">
        <Field label="Danh mục">
          <select
            name="category_id"
            required
            defaultValue={product.category_id || categories[0]?.id}
          >
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Giá bán (₫)">
          <input
            name="base_price"
            type="number"
            required
            min="0"
            max="9999999999.99"
            step="0.01"
            defaultValue={product.base_price}
          />
        </Field>
      </div>
      <Field label="Mô tả">
        <textarea
          name="description"
          rows="2"
          defaultValue={product.description || ''}
        />
      </Field>
      <Field label="Đường dẫn ảnh">
        <input
          name="image_url"
          placeholder="/assets/menu/… hoặc https://…"
          value={photo}
          onChange={(e) => setPhoto(e.target.value)}
        />
      </Field>
      <details className="admin-gallery">
        <summary>Chọn ảnh có sẵn</summary>
        <div>
          {Object.entries(demoPhotos).map(([name, url]) => (
            <button
              type="button"
              key={url}
              title={name}
              aria-label={'Dùng ảnh ' + name}
              aria-pressed={photo === url}
              onClick={() => setPhoto(url)}
            >
              <img src={url} alt="" />
              <span>{name}</span>
            </button>
          ))}
        </div>
      </details>
      <label className="admin-check">
        <input
          type="checkbox"
          name="available"
          defaultChecked={product.is_available ?? true}
        />
        Đang bán
      </label>
      <div className="admin-subhead">
        <h3>Size và topping</h3>
        <button
          type="button"
          className="secondary"
          onClick={() =>
            setOptions((old) => [
              ...old,
              {
                key: 'new-' + ++next.current,
                type: 'size',
                name: '',
                extra_price: '0',
              },
            ])
          }
        >
          <Plus size={15} />
          Thêm tùy chọn
        </button>
      </div>
      {options.map((o, i) => (
        <div key={o.key} className="admin-option">
          <Field label={'Loại ' + (i + 1)}>
            <select
              value={o.type}
              onChange={(e) => change(o.key, 'type', e.target.value)}
            >
              <option value="size">Size</option>
              <option value="topping">Topping</option>
            </select>
          </Field>
          <Field label={'Tên tùy chọn ' + (i + 1)}>
            <input
              required
              maxLength={160}
              value={o.name}
              onChange={(e) => change(o.key, 'name', e.target.value)}
            />
          </Field>
          <Field label={'Phụ thu ' + (i + 1) + ' (₫)'}>
            <input
              required
              type="number"
              min="0"
              step="0.01"
              max="9999999999.99"
              value={o.extra_price}
              onChange={(e) => change(o.key, 'extra_price', e.target.value)}
            />
          </Field>
          <button
            className="icon"
            type="button"
            aria-label={'Bỏ tùy chọn ' + (i + 1)}
            onClick={() =>
              setOptions((old) => old.filter((x) => x.key !== o.key))
            }
          >
            <Trash2 size={16} />
          </button>
        </div>
      ))}
    </EditDialog>
  );
}

export function Catalog() {
  const [revision, setRevision] = useState(0),
    [tab, setTab] = useState('products'),
    [cat, setCat] = useState(''),
    [query, setQuery] = useState('');
  const [edit, setEdit] = useState(null),
    [notice, setNotice] = useState('');
  const catalog = useData('admin-catalog-' + revision, () =>
    Promise.all([api('/menu/categories'), api('/menu/products')])
  );
  const [categories, products] = visibleCatalog(...(catalog.data || [[], []]));
  const groups = new Map(categories.map((c) => [c.id, c.name]));
  const productTab = tab === 'products';
  const rows = productTab
    ? products.filter(
        (p) => (!cat || p.category_id === cat) && matches(query, p.name)
      )
    : categories.filter((c) => matches(query, c.name));
  function refresh() {
    setRevision((n) => n + 1);
  }
  function done(message) {
    setNotice(message);
    setEdit(null);
    refresh();
  }
  function newRecord() {
    setEdit({
      kind: productTab && categories.length ? 'product' : 'category',
      row: productTab ? { category_id: cat } : {},
    });
  }
  const row = edit?.row;
  return (
    <section className="admin-page">
      <AdminHeader
        title="Quản lý món"
        description="Quản lý món, giá bán và danh mục tại quầy."
        action={
          catalog.data &&
          (productTab && categories.length ? 'Thêm món' : 'Thêm danh mục')
        }
        onAction={newRecord}
      />
      <div className="panel">
        <div className="chips">
          {[
            ['products', 'Món'],
            ['categories', 'Danh mục'],
          ].map(([v, n]) => (
            <button
              key={v}
              aria-pressed={tab === v}
              onClick={() => {
                setTab(v);
                setQuery('');
                setNotice('');
              }}
            >
              {n}
            </button>
          ))}
        </div>
        <div className="admin-tools">
          <SearchBox
            label={productTab ? 'Tìm món' : 'Tìm danh mục'}
            value={query}
            onChange={setQuery}
          />
          {productTab && (
            <select
              aria-label="Lọc danh mục"
              value={cat}
              onChange={(e) => setCat(e.target.value)}
            >
              <option value="">Tất cả danh mục</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          )}
        </div>
        <p className="admin-feedback" role="status">
          {notice}
        </p>
        <DataList request={catalog} empty={!rows.length} onRetry={refresh}>
          {rows.map((r) => (
            <article key={r.id} className="admin-row">
              {productTab && (
                <ProductPhoto
                  product={r}
                  category={groups.get(r.category_id)}
                  className="admin-photo"
                />
              )}
              <div className="admin-name">
                <b>{r.name}</b>
                <small>
                  {productTab
                    ? groups.get(r.category_id) + ' · ' + money(r.base_price)
                    : 'Thứ tự ' +
                      r.sort_order +
                      ' · ' +
                      products.filter((p) => p.category_id === r.id).length +
                      ' món'}
                </small>
              </div>
              {productTab && (
                <button
                  className="admin-toggle"
                  title="Đổi trạng thái bán"
                  aria-label={'Đổi trạng thái bán ' + r.name}
                  onClick={() => setEdit({ kind: 'availability', row: r })}
                >
                  <Status on={r.is_available} yes="Đang bán" no="Ngừng bán" />
                </button>
              )}
              <div className="admin-row-actions">
                <button
                  className="icon"
                  aria-label={'Chỉnh sửa ' + r.name}
                  onClick={() =>
                    setEdit({
                      kind: productTab ? 'product' : 'category',
                      row: r,
                    })
                  }
                >
                  <Pencil size={16} />
                </button>
                <button
                  className="icon"
                  aria-label={'Xóa ' + r.name}
                  onClick={() =>
                    setEdit({
                      kind: productTab ? 'deleteProduct' : 'deleteCategory',
                      row: r,
                    })
                  }
                >
                  <Trash2 size={16} />
                </button>
              </div>
            </article>
          ))}
        </DataList>
      </div>
      {edit?.kind === 'product' && (
        <ProductEditor
          product={row}
          categories={categories}
          onClose={() => setEdit(null)}
          onDone={(p) => done('Đã lưu món ' + p.name + '.')}
        />
      )}
      {edit?.kind === 'category' && (
        <EditDialog
          title={row.id ? 'Chỉnh sửa danh mục' : 'Thêm danh mục'}
          submit={row.id ? 'Lưu thay đổi' : 'Tạo danh mục'}
          onClose={() => setEdit(null)}
          onSave={(f) =>
            api('/menu/categories' + (row.id ? '/' + row.id : ''), {
              method: row.id ? 'PUT' : 'POST',
              body: {
                name: textField(f, 'name'),
                sort_order: Number(f.get('sort_order')),
              },
            })
          }
          onDone={(c) => done('Đã lưu danh mục ' + c.name + '.')}
        >
          <Field label="Tên danh mục">
            <input
              name="name"
              defaultValue={row.name}
              required
              maxLength={160}
            />
          </Field>
          <Field label="Thứ tự hiển thị">
            <input
              type="number"
              name="sort_order"
              min="-2147483648"
              max="2147483647"
              required
              defaultValue={row.sort_order ?? 0}
            />
          </Field>
        </EditDialog>
      )}
      {edit?.kind === 'availability' && (
        <EditDialog
          title={row.is_available ? 'Tạm ngừng bán món' : 'Mở bán lại món'}
          submit={row.is_available ? 'Ngừng bán' : 'Mở bán'}
          onClose={() => setEdit(null)}
          onSave={() =>
            api('/menu/products/' + row.id + '/availability', {
              method: 'PATCH',
              body: { is_available: !row.is_available },
            })
          }
          onDone={() =>
            done('Đã cập nhật trạng thái bán của ' + row.name + '.')
          }
        >
          <p>
            {row.name} · {money(row.base_price)}
          </p>
        </EditDialog>
      )}
      {(edit?.kind === 'deleteProduct' || edit?.kind === 'deleteCategory') && (
        <EditDialog
          title={edit.kind === 'deleteProduct' ? 'Xóa món' : 'Xóa danh mục'}
          submit="Xác nhận xóa"
          danger
          onClose={() => setEdit(null)}
          disabled={
            edit.kind === 'deleteCategory' &&
            products.some((p) => p.category_id === row.id)
          }
          onSave={() =>
            api(
              '/menu/' +
                (edit.kind === 'deleteProduct' ? 'products' : 'categories') +
                '/' +
                row.id,
              { method: 'DELETE' }
            )
          }
          onDone={() => {
            if (cat === row.id) setCat('');
            done('Đã xóa ' + row.name + '.');
          }}
        >
          <p>
            {edit.kind === 'deleteCategory' &&
            products.some((p) => p.category_id === row.id)
              ? 'Hãy chuyển các món sang danh mục khác trước khi xóa ' +
                row.name +
                '.'
              : 'Xóa ' + row.name + ' khỏi thực đơn?'}
          </p>
        </EditDialog>
      )}
    </section>
  );
}
