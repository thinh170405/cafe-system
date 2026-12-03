import React, { useEffect, useRef, useState } from 'react';
import { Plus, Minus, Trash2, Search, Send, ShoppingBag } from 'lucide-react';
import { api, money } from '../api';
import { useData } from '../hooks';
import { Dialog, Empty, ErrorLine } from '../ui';
import { ProductPhoto } from './ProductPhoto';
import { visibleCatalog } from '../demoData';

function searchable(text) {
  return text
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replaceAll('đ', 'd')
    .trim();
}
function readDraft(key) {
  try {
    return JSON.parse(sessionStorage.getItem(key)) || [];
  } catch {
    return [];
  }
}
function Config({ product, onSave, onClose }) {
  const [ids, setIds] = useState([]),
    [quantity, setQuantity] = useState(1),
    [note, setNote] = useState('');
  const options = product.options || [];
  function choose(o) {
    if (ids.includes(o.id)) return setIds(ids.filter((id) => id !== o.id));
    const keep =
      o.type === 'size'
        ? ids.filter(
            (id) => !options.some((v) => v.id === id && v.type === 'size')
          )
        : ids;
    setIds([...keep, o.id]);
  }
  const opts = options.filter((o) => ids.includes(o.id));
  const price =
    Number(product.base_price) +
    opts.reduce((sum, o) => sum + Number(o.extra_price), 0);
  return (
    <Dialog title={product.name} onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSave({
            product_id: product.id,
            name: product.name,
            unit: price,
            quantity,
            option_ids: ids,
            optionNames: opts.map((o) => o.name),
            note: note.trim(),
          });
        }}
      >
        <div className="config-product">
          <ProductPhoto product={product} />
          <div>
            <small>Đơn giá</small>
            <strong>{money(product.base_price)}</strong>
            {product.description && <p>{product.description}</p>}
          </div>
        </div>
        {options.length > 0 && (
          <fieldset>
            <legend>Tùy chọn món</legend>
            {options.map((o) => (
              <label className="choice" key={o.id}>
                <input
                  type="checkbox"
                  checked={ids.includes(o.id)}
                  onChange={() => choose(o)}
                />
                {o.name}
                <span>+{money(o.extra_price)}</span>
              </label>
            ))}
          </fieldset>
        )}
        <label htmlFor="line-note">Ghi chú pha chế</label>
        <input
          id="line-note"
          maxLength={1000}
          placeholder="Ví dụ: ít đá, giảm ngọt"
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        <label htmlFor="quantity">Số lượng</label>
        <div className="config-stepper">
          <button
            type="button"
            className="icon"
            aria-label="Giảm số lượng"
            disabled={quantity <= 1}
            onClick={() => setQuantity(Number(quantity) - 1)}
          >
            <Minus size={16} />
          </button>
          <input
            id="quantity"
            type="number"
            required
            min="1"
            max="1000"
            value={quantity}
            onChange={(e) =>
              setQuantity(e.target.value === '' ? '' : Number(e.target.value))
            }
          />
          <button
            type="button"
            className="icon"
            aria-label="Tăng số lượng"
            disabled={quantity >= 1000}
            onClick={() => setQuantity(Number(quantity) + 1)}
          >
            <Plus size={16} />
          </button>
        </div>
        <button className="primary wide" type="submit">
          <Plus size={16} />
          Thêm vào phiếu · {money(price * quantity)}
        </button>
      </form>
    </Dialog>
  );
}
export function Menu({ table, target, user, onOrder, revision }) {
  const receiptRef = useRef(null);
  const [receiptVisible, setReceiptVisible] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) =>
      setReceiptVisible(entry.isIntersecting)
    );
    observer.observe(receiptRef.current);
    return () => observer.disconnect();
  }, []);
  const key = 'nep.draft.' + [user.id, table.id, target].join('.');
  const [lines, setLines] = useState(() => readDraft(key)),
    [cat, setCat] = useState(''),
    [search, setSearch] = useState('');
  const [product, setProduct] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const catalog = useData(
    'menu',
    () => Promise.all([api('/menu/categories'), api('/menu/products')]),
    retry + revision
  );
  const [cats, products] = visibleCatalog(...(catalog.data || [[], []]));
  function save(next) {
    setLines(next);
    sessionStorage.setItem(key, JSON.stringify(next));
  }
  function qty(i, delta) {
    save(
      lines
        .map((l, n) =>
          n === i ? { ...l, quantity: Math.min(1000, l.quantity + delta) } : l
        )
        .filter((l) => l.quantity > 0)
    );
  }
  async function send() {
    if (busy || !lines.length) return;
    setBusy(true);
    setError('');
    const items = lines.map(({ product_id, option_ids, quantity, note }) => ({
      product_id,
      option_ids,
      quantity,
      note: note || null,
    }));
    try {
      const data = target
        ? await api('/orders/' + target + '/items', {
            method: 'POST',
            body: { items },
          })
        : await api('/orders', {
            method: 'POST',
            body: { table_id: table.id, items },
          });
      sessionStorage.removeItem(key);
      onOrder(target || data.id);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }
  const query = searchable(search);
  const count = lines.reduce((sum, l) => sum + l.quantity, 0);
  const total = lines.reduce((sum, l) => sum + l.quantity * l.unit, 0);
  const visible = products.filter(
    (p) => (!cat || p.category_id === cat) && searchable(p.name).includes(query)
  );
  return (
    <>
      <div className="section-head">
        <div>
          <h1>{target ? 'Gọi thêm món' : 'Gọi món'}</h1>
          <p>
            {table.name} ·{' '}
            {/^khu/i.test(table.zone) ? table.zone : 'Khu ' + table.zone}
          </p>
        </div>
      </div>
      <div className="split menu-layout">
        <section className="panel">
          <div className="input-icon">
            <Search />
            <input
              aria-label="Tìm món"
              placeholder="Tìm theo tên món"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className="chips">
            {[{ id: '', name: 'Tất cả' }, ...cats].map((c) => (
              <button
                key={c.id}
                aria-pressed={cat === c.id}
                onClick={() => setCat(c.id)}
              >
                {c.name}
              </button>
            ))}
          </div>
          <ErrorLine text={catalog.error} />
          {catalog.error && (
            <button
              className="secondary"
              onClick={() => setRetry((v) => v + 1)}
            >
              Tải lại thực đơn
            </button>
          )}
          <div className="product-grid">
            {visible.map((p) => {
              const group = cats.find((c) => c.id === p.category_id)?.name;
              const inCart = lines
                .filter((l) => l.product_id === p.id)
                .reduce((n, l) => n + l.quantity, 0);
              return (
                <button
                  key={p.id}
                  className="product"
                  disabled={!p.is_available || busy}
                  onClick={() => {
                    setError('');
                    setProduct(p);
                  }}
                >
                  <span className="menu-photo-frame">
                    <ProductPhoto product={p} category={group} />
                    {!p.is_available && (
                      <span className="menu-stamp unavailable">
                        Tạm hết món
                      </span>
                    )}
                    {inCart > 0 && (
                      <span className="menu-stamp in-cart">
                        {inCart} trong phiếu
                      </span>
                    )}
                  </span>
                  <span className="menu-card-body">
                    <small>{group}</small>
                    <b>{p.name}</b>
                    <span className="menu-card-foot">
                      <strong>{money(p.base_price)}</strong>
                      {p.is_available && (
                        <span className="menu-add" aria-hidden="true">
                          <Plus size={16} />
                        </span>
                      )}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
          {!visible.length && !catalog.error && (
            <Empty>
              {catalog.data
                ? 'Không tìm thấy món phù hợp.'
                : 'Đang tải thực đơn…'}
            </Empty>
          )}
        </section>
        <aside
          className="panel side-detail menu-ticket"
          ref={receiptRef}
          tabIndex={-1}
          aria-label="Phiếu gọi món"
        >
          <div className="panel-head">
            <h2>Phiếu gọi món</h2>
            <span className="muted">{count} món</span>
          </div>
          <p className="muted">{table.name}</p>
          {!lines.length && (
            <Empty>Chọn món từ thực đơn để thêm vào phiếu.</Empty>
          )}
          {lines.map((l, i) => (
            <div className="cart-line" key={i}>
              <ProductPhoto
                product={products.find((p) => p.id === l.product_id) || l}
                className="cart-photo"
              />
              <div>
                <b>{l.name}</b>
                <small>
                  {[...l.optionNames, l.note].filter(Boolean).join(' · ')}
                </small>
                <div className="step">
                  <button
                    disabled={busy}
                    aria-label={'Giảm ' + l.name}
                    onClick={() => qty(i, -1)}
                  >
                    <Minus size={13} />
                  </button>
                  {l.quantity}
                  <button
                    disabled={busy || l.quantity >= 1000}
                    aria-label={'Tăng ' + l.name}
                    onClick={() => qty(i, 1)}
                  >
                    <Plus size={13} />
                  </button>
                </div>
              </div>
              <div>
                <b>{money(l.unit * l.quantity)}</b>
                <button
                  disabled={busy}
                  className="icon"
                  aria-label={'Bỏ ' + l.name}
                  onClick={() => save(lines.filter((_, j) => j !== i))}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            </div>
          ))}
          <div className="total">
            <span>Tạm tính</span>
            <b>{money(total)}</b>
          </div>
          <ErrorLine text={error} />
          <button
            className="primary wide"
            disabled={!lines.length || busy}
            onClick={send}
          >
            <Send size={16} />
            {busy ? 'Đang gửi…' : 'Gửi đơn'}
          </button>
        </aside>
      </div>
      {count > 0 && !receiptVisible && (
        <button
          className="menu-cart-shortcut primary"
          onClick={() => {
            receiptRef.current?.scrollIntoView({ block: 'start' });
            receiptRef.current?.focus({ preventScroll: true });
          }}
        >
          <ShoppingBag size={17} />
          Xem phiếu ({count})<strong>{money(total)}</strong>
        </button>
      )}
      {product && (
        <Config
          product={product}
          onClose={() => setProduct(null)}
          onSave={(l) => {
            if (lines.length < 50) save([...lines, l]);
            else setError('Mỗi phiếu tối đa 50 dòng món.');
            setProduct(null);
          }}
        />
      )}
    </>
  );
}
