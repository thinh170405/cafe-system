import React, { useRef, useState } from 'react';
import { ArrowDownToLine, Pencil, Plus, Trash2 } from 'lucide-react';
import { api } from '../api';
import { useData } from '../hooks';
import { Empty, ErrorLine } from '../ui';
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

const fmt = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 3 });
function IngredientEditor({ item, onDone, onClose }) {
  async function save(f) {
    const body = {
      name: textField(f, 'name'),
      unit: textField(f, 'unit'),
      min_stock: textField(f, 'min_stock'),
    };
    const stock = textField(f, 'stock_quantity');
    if (!item.id || Number(stock) !== Number(item.stock_quantity))
      body.stock_quantity = stock;
    if (item.id) body.id = item.id;
    return api('/inventory/ingredients', {
      method: item.id ? 'PUT' : 'POST',
      body,
    });
  }
  return (
    <EditDialog
      title={item.id ? 'Chỉnh sửa nguyên liệu' : 'Thêm nguyên liệu'}
      submit={item.id ? 'Lưu thay đổi' : 'Tạo nguyên liệu'}
      onSave={save}
      onClose={onClose}
      onDone={onDone}
    >
      <Field label="Tên nguyên liệu">
        <input required maxLength={160} name="name" defaultValue={item.name} />
      </Field>
      <Field label="Đơn vị">
        <input
          required
          maxLength={32}
          name="unit"
          placeholder="g, ml, cái…"
          defaultValue={item.unit}
        />
      </Field>
      <div className="admin-pair">
        <Field label={item.id ? 'Tồn sau kiểm kê' : 'Tồn đầu kỳ'}>
          <input
            required
            name="stock_quantity"
            type="number"
            min="0"
            step="0.001"
            defaultValue={item.stock_quantity ?? 0}
          />
        </Field>
        <Field label="Ngưỡng cảnh báo">
          <input
            required
            name="min_stock"
            type="number"
            min="0"
            step="0.001"
            defaultValue={item.min_stock ?? 0}
          />
        </Field>
      </div>
      {item.id && (
        <small>
          Khi nhận thêm hàng, dùng nút Nhập kho để cộng vào tồn hiện tại.
        </small>
      )}
    </EditDialog>
  );
}
function RecipeEditor({ product, recipe, ingredients, onDone, onClose }) {
  const [lines, setLines] = useState(() =>
    recipe.ingredients.map((l) => ({ ...l, key: l.ingredient_id }))
  );
  const nextKey = useRef(0);
  function modify(key, field, value) {
    setLines((old) =>
      old.map((l) => (l.key === key ? { ...l, [field]: value } : l))
    );
  }
  function add() {
    const next = ingredients.find(
      (i) => !lines.some((l) => l.ingredient_id === i.id)
    );
    if (next) {
      const key = 'new-' + nextKey.current++;
      setLines((old) => [
        ...old,
        { key, ingredient_id: next.id, quantity: '1' },
      ]);
    }
  }
  return (
    <EditDialog
      title={'Công thức · ' + product.name}
      submit="Lưu công thức"
      onSave={() =>
        api('/inventory/recipes/' + product.id, {
          method: 'PUT',
          body: {
            ingredients: lines.map(({ ingredient_id, quantity }) => ({
              ingredient_id,
              quantity,
            })),
          },
        })
      }
      onDone={onDone}
      onClose={onClose}
    >
      <p>Định lượng cho một phần {product.name}.</p>
      {lines.map((l, index) => {
        const item = ingredients.find((i) => i.id === l.ingredient_id);
        return (
          <div className="admin-recipe-line" key={l.key}>
            <Field label={'Nguyên liệu ' + (index + 1)}>
              <select
                value={l.ingredient_id}
                onChange={(e) => modify(l.key, 'ingredient_id', e.target.value)}
              >
                {ingredients.map((i) => (
                  <option
                    key={i.id}
                    value={i.id}
                    disabled={lines.some(
                      (o) => o.key !== l.key && o.ingredient_id === i.id
                    )}
                  >
                    {i.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field
              label={
                'Định lượng ' +
                (index + 1) +
                (item ? ' (' + item.unit + ')' : '')
              }
            >
              <input
                type="number"
                required
                min="0.001"
                step="0.001"
                value={l.quantity}
                onChange={(e) => modify(l.key, 'quantity', e.target.value)}
              />
            </Field>
            <button
              className="icon"
              type="button"
              aria-label={'Bỏ nguyên liệu ' + (index + 1)}
              onClick={() =>
                setLines((old) => old.filter((x) => x.key !== l.key))
              }
            >
              <Trash2 size={16} />
            </button>
          </div>
        );
      })}
      <button
        className="secondary"
        type="button"
        disabled={lines.length >= Math.min(ingredients.length, 100)}
        onClick={add}
      >
        <Plus size={15} />
        Thêm dòng nguyên liệu
      </button>
      {!lines.length && (
        <p className="muted">
          Món chưa có định lượng sẽ bị kho từ chối khi đặt.
        </p>
      )}
    </EditDialog>
  );
}

function Recipes({ ingredients, revision, refresh }) {
  const products = useData(
    'admin-recipe-products',
    () => api('/menu/products'),
    revision
  );
  const [selected, setSelected] = useState(''),
    [editing, setEditing] = useState(false),
    [notice, setNotice] = useState('');
  const product =
    products.data?.find((p) => p.id === selected) || products.data?.[0];
  const recipe = useData(
    product?.id,
    () => api('/inventory/recipes/' + product.id),
    revision
  );
  const names = new Map(ingredients.map((i) => [i.id, i]));
  return (
    <div>
      <ErrorLine text={products.error || recipe.error} />
      {(products.error || recipe.error) && (
        <button className="secondary" onClick={refresh}>
          Tải lại công thức
        </button>
      )}
      {products.data?.length === 0 ? (
        <Empty>Thêm món vào thực đơn để lập công thức.</Empty>
      ) : (
        <>
          <div className="admin-tools">
            <Field label="Chọn món xem công thức">
              <select
                value={product?.id || ''}
                onChange={(e) => {
                  setSelected(e.target.value);
                  setNotice('');
                }}
              >
                {products.data?.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </Field>
            <button
              className="secondary"
              disabled={!recipe.data || !ingredients.length}
              onClick={() => setEditing(true)}
            >
              <Pencil size={16} />
              Sửa công thức
            </button>
          </div>
          <p className="admin-feedback" role="status">
            {notice}
          </p>
          {recipe.data ? (
            recipe.data.ingredients.length ? (
              recipe.data.ingredients.map((l) => (
                <div className="admin-row" key={l.ingredient_id}>
                  <b className="admin-name">
                    {names.get(l.ingredient_id)?.name || l.ingredient_id}
                  </b>
                  <span>
                    {fmt.format(l.quantity)} {names.get(l.ingredient_id)?.unit}
                  </span>
                </div>
              ))
            ) : (
              <Empty>Chưa có công thức cho món này.</Empty>
            )
          ) : (
            !recipe.error && <p>Đang tải công thức…</p>
          )}
          {editing && recipe.data && (
            <RecipeEditor
              key={product.id}
              recipe={recipe.data}
              product={product}
              ingredients={ingredients}
              onClose={() => setEditing(false)}
              onDone={() => {
                setEditing(false);
                setNotice('Đã lưu công thức ' + product.name + '.');
                refresh();
              }}
            />
          )}
        </>
      )}
    </div>
  );
}
export function Inventory({ revision, reload }) {
  const [tab, setTab] = useState('all'),
    [query, setQuery] = useState(''),
    [edit, setEdit] = useState(null),
    [notice, setNotice] = useState('');
  const items = useData(
    'admin-stock',
    () => api('/inventory/ingredients'),
    revision
  );
  const low = useData(
    tab === 'low' ? 'admin-low' : null,
    () => api('/inventory/low-stock'),
    revision
  );
  const request = tab === 'low' ? low : items;
  const rows = (request.data || []).filter((i) =>
    matches(query, i.name, i.unit)
  );
  function done(msg) {
    setEdit(null);
    setNotice(msg);
    reload();
  }
  return (
    <section className="admin-page">
      <AdminHeader
        title="Kho nguyên liệu"
        description="Kiểm tra lượng tồn, nhập hàng và quản lý định lượng từng món."
        action="Thêm nguyên liệu"
        onAction={() => setEdit({ kind: 'edit', item: {} })}
      />
      <div className="panel">
        <div className="chips">
          {[
            ['all', 'Nguyên liệu'],
            ['low', 'Sắp hết'],
            ['recipes', 'Công thức món'],
          ].map(([v, n]) => (
            <button
              key={v}
              aria-pressed={tab === v}
              onClick={() => {
                setTab(v);
                setNotice('');
              }}
            >
              {n}
            </button>
          ))}
        </div>
        {tab === 'recipes' ? (
          <>
            <ErrorLine text={items.error} />
            <Recipes
              ingredients={items.data || []}
              revision={revision}
              refresh={reload}
            />
          </>
        ) : (
          <>
            <SearchBox
              label="Tìm nguyên liệu"
              value={query}
              onChange={setQuery}
            />
            <p className="admin-feedback" role="status">
              {notice}
            </p>
            <DataList request={request} empty={!rows.length} onRetry={reload}>
              {rows.map((i) => (
                <article className="admin-row" key={i.id}>
                  <div className="admin-name">
                    <b>{i.name}</b>
                    <small>
                      Ngưỡng {fmt.format(i.min_stock)} {i.unit}
                    </small>
                  </div>
                  <strong>
                    {fmt.format(i.stock_quantity)} {i.unit}
                  </strong>
                  <Status
                    on={Number(i.stock_quantity) > Number(i.min_stock)}
                    yes="Đủ kho"
                    no="Sắp hết"
                  />
                  <div className="admin-row-actions">
                    <button
                      className="secondary small-btn"
                      aria-label={'Nhập kho ' + i.name}
                      onClick={() => setEdit({ kind: 'import', item: i })}
                    >
                      <ArrowDownToLine size={15} />
                      Nhập kho
                    </button>
                    <button
                      className="icon"
                      aria-label={'Chỉnh sửa ' + i.name}
                      onClick={() => setEdit({ kind: 'edit', item: i })}
                    >
                      <Pencil size={16} />
                    </button>
                  </div>
                </article>
              ))}
            </DataList>
          </>
        )}
      </div>
      {edit?.kind === 'edit' && (
        <IngredientEditor
          item={edit.item}
          onClose={() => setEdit(null)}
          onDone={(i) => done('Đã lưu nguyên liệu ' + i.name + '.')}
        />
      )}
      {edit?.kind === 'import' && (
        <EditDialog
          title={'Nhập kho · ' + edit.item.name}
          submit="Xác nhận nhập"
          onClose={() => setEdit(null)}
          onSave={(f) =>
            api('/inventory/ingredients/' + edit.item.id + '/import', {
              method: 'POST',
              body: { quantity: textField(f, 'quantity') },
            })
          }
          onDone={(i) =>
            done(
              'Đã nhập kho. ' +
                i.name +
                ' còn ' +
                fmt.format(i.stock_quantity) +
                ' ' +
                i.unit +
                '.'
            )
          }
        >
          <Field label={'Số lượng nhập (' + edit.item.unit + ')'}>
            <input
              name="quantity"
              type="number"
              min="0.001"
              step="0.001"
              required
              autoFocus
            />
          </Field>
        </EditDialog>
      )}
    </section>
  );
}
