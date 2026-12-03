import React, { useRef, useState } from 'react';
import { ArrowDownToLine, ClipboardCheck, Pencil, Plus, Trash2 } from 'lucide-react';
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
    if (!item.id) body.stock_quantity = textField(f, 'stock_quantity');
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
        {!item.id && <Field label="Tồn đầu kỳ">
          <input
            required
            name="stock_quantity"
            type="number"
            min="0"
            step="0.001"
            defaultValue={item.stock_quantity ?? 0}
          />
        </Field>}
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
      {item.id && <small>Để cập nhật số lượng thực tế, dùng nút Kiểm kho.</small>}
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

const movementLabels = {
  import: 'Nhập kho',
  consume: 'Tiêu hao theo công thức',
  release: 'Hoàn kho',
  adjust: 'Điều chỉnh kiểm kê',
};

function Movements({ ingredients, revision, refresh }) {
  const [ingredientId, setIngredientId] = useState('');
  const [kind, setKind] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ page: String(page), page_size: '20' });
  if (ingredientId) params.set('ingredient_id', ingredientId);
  if (kind) params.set('type', kind);
  if (start) params.set('start', start);
  if (end) params.set('end', end);
  const history = useData(
    'inventory-movements-' + params,
    () => api('/inventory/movements?' + params),
    revision
  );
  const rows = history.data?.items || [];
  const total = history.data?.total_count || 0;
  const change = (setter) => (event) => {
    setter(event.target.value);
    setPage(1);
  };
  return (
    <>
      <div className="admin-tools movement-filters">
        <Field label="Nguyên liệu">
          <select value={ingredientId} onChange={change(setIngredientId)}>
            <option value="">Tất cả</option>
            {ingredients.map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </select>
        </Field>
        <Field label="Loại biến động">
          <select value={kind} onChange={change(setKind)}>
            <option value="">Tất cả</option>
            {Object.entries(movementLabels).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </Field>
        <Field label="Từ ngày">
          <input type="date" value={start} onChange={change(setStart)} />
        </Field>
        <Field label="Đến ngày">
          <input type="date" value={end} onChange={change(setEnd)} />
        </Field>
      </div>
      <DataList request={history} empty={!rows.length} onRetry={refresh}>
        {rows.map((entry) => (
          <article className="admin-row stock-movement" key={entry.id}>
            <div className="admin-name">
              <b>{entry.ingredient_name}</b>
              <small>{new Date(entry.created_at).toLocaleString('vi-VN')}</small>
            </div>
            <span>{movementLabels[entry.type]}</span>
            <strong className={Number(entry.delta) < 0 ? 'movement-out' : 'movement-in'}>
              {entry.delta === null ? '± ' : Number(entry.delta) > 0 ? '+ ' : '− '}
              {fmt.format(entry.quantity)} {entry.unit}
            </strong>
            <small>{entry.ref ? 'Đơn #' + entry.ref.slice(0, 8).toUpperCase() :
              entry.delta === null ? 'Điều chỉnh cũ, chưa rõ chiều' : 'Thao tác tại kho'}</small>
          </article>
        ))}
      </DataList>
      {!!history.data && <div className="admin-tools movement-pages">
        <small>{total} lần biến động · Trang {page}/{Math.max(1, Math.ceil(total / 20))}</small>
        <button className="secondary" disabled={page <= 1}
          onClick={() => setPage((old) => old - 1)}>Trang trước</button>
        <button className="secondary" disabled={page * 20 >= total}
          onClick={() => setPage((old) => old + 1)}>Trang sau</button>
      </div>}
    </>
  );
}

function Counts({ revision, refresh }) {
  const history = useData('inventory-counts', () => api('/inventory/counts'), revision);
  return (
    <DataList request={history} empty={!history.data?.length} onRetry={refresh}>
      {history.data?.map((entry) => (
        <article className="admin-row stock-movement" key={entry.id}>
          <div className="admin-name">
            <b>{entry.ingredient_name}</b>
            <small>{new Date(entry.created_at).toLocaleString('vi-VN')}</small>
          </div>
          <span>Sổ sách {fmt.format(entry.expected_quantity)} {entry.unit}</span>
          <strong>Thực đếm {fmt.format(entry.actual_quantity)} {entry.unit}</strong>
          <span className={Number(entry.variance) < 0 ? 'movement-out' : 'movement-in'}>
            Chênh lệch {Number(entry.variance) > 0 ? '+' : ''}{fmt.format(entry.variance)} {entry.unit}
          </span>
          <small>{entry.note || 'Không có ghi chú'}</small>
        </article>
      ))}
    </DataList>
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
        description="Theo dõi tồn theo công thức, nhập hàng và kiểm đếm số thực tế."
        action="Thêm nguyên liệu"
        onAction={() => setEdit({ kind: 'edit', item: {} })}
      />
      <div className="panel">
        <div className="chips">
          {[
            ['all', 'Nguyên liệu'],
            ['low', 'Sắp hết'],
            ['movements', 'Lịch sử nhập xuất'],
            ['counts', 'Lịch sử kiểm kho'],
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
        {tab === 'counts' ? (
          <Counts revision={revision} refresh={reload} />
        ) : tab === 'movements' ? (
          <Movements ingredients={items.data || []} revision={revision} refresh={reload} />
        ) : tab === 'recipes' ? (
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
                      Tồn sổ sách {fmt.format(i.stock_quantity)} {i.unit} · Đã giữ{' '}
                      {fmt.format(i.reserved_quantity || 0)} {i.unit} · Ngưỡng{' '}
                      {fmt.format(i.min_stock)} {i.unit}
                    </small>
                  </div>
                  <strong>
                    Khả dụng {fmt.format(i.available_quantity ?? Number(i.stock_quantity) - Number(i.reserved_quantity || 0))} {i.unit}
                  </strong>
                  <Status
                    on={Number(i.available_quantity ?? Number(i.stock_quantity) - Number(i.reserved_quantity || 0)) > Number(i.min_stock)}
                    yes="Đủ kho"
                    no="Sắp hết"
                  />
                  <div className="admin-row-actions">
                    <button
                      className="secondary small-btn"
                      aria-label={'Kiểm kho ' + i.name}
                      onClick={() => setEdit({ kind: 'count', item: i })}
                    >
                      <ClipboardCheck size={15} />
                      Kiểm kho
                    </button>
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
      {edit?.kind === 'count' && (
        <EditDialog
          title={'Kiểm kho · ' + edit.item.name}
          submit="Ghi nhận thực đếm"
          onClose={() => setEdit(null)}
          onSave={(f) => api('/inventory/ingredients/' + edit.item.id + '/count', {
            method: 'POST',
            body: {
              actual_quantity: textField(f, 'actual_quantity'),
              note: textField(f, 'note') || null,
            },
          })}
          onDone={(entry) => done('Đã kiểm kho ' + entry.ingredient_name + '. Chênh lệch ' + fmt.format(entry.variance) + ' ' + entry.unit + '.')}
        >
          <p>Sổ sách hiện tại: {fmt.format(edit.item.stock_quantity)} {edit.item.unit}. Số này đã tính lượng dùng theo công thức; hãy nhập số còn lại đếm được.</p>
          <Field label={'Số thực đếm (' + edit.item.unit + ')'}>
            <input name="actual_quantity" type="number" min="0" step="0.001" required autoFocus />
          </Field>
          <Field label="Ghi chú chênh lệch (hỏng, đổ vỡ, hao hụt…)">
            <input name="note" maxLength={500} />
          </Field>
        </EditDialog>
      )}
    </section>
  );
}
