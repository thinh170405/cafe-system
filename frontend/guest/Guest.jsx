import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { guestApi, money } from '../api';
import { Brand, ErrorLine } from '../ui';
import { isFixtureCategory } from '../demoData';
import { ProductPhoto } from '../pos/ProductPhoto';

function searchable(value) {
  return value.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replaceAll('đ', 'd');
}

export function Guest({ tableId }) {
  const storageKey = 'nep.guest.' + tableId;
  const [token, setToken] = useState(() => sessionStorage.getItem(storageKey) || '');
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [search, setSearch] = useState('');
  const [cart, setCart] = useState([]);
  const [orders, setOrders] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    guestApi('/table-sessions/' + tableId + '/guest', { method: 'POST' })
      .then((value) => {
        sessionStorage.setItem(storageKey, value.guest_token);
        setToken(value.guest_token);
      }).catch((e) => {
        sessionStorage.removeItem(storageKey);
        setToken('');
        setError(e.message);
      });
  }, [tableId]);
  useEffect(() => {
    if (!token) return;
    Promise.all([guestApi('/guest/menu/categories'), guestApi('/guest/menu/products')])
      .then(([categories, items]) => {
        const shownCategories = categories.filter((category) => !isFixtureCategory(category));
        const fixtureIds = new Set(categories.filter(isFixtureCategory).map((c) => c.id));
        setCategories(shownCategories);
        setProducts(items.filter((item) => !fixtureIds.has(item.category_id)));
      })
      .catch((e) => setError(e.message));
  }, [token]);
  useEffect(() => {
    if (!token || !orders.length) return;
    const refresh = async () => {
      const next = await Promise.all(
        orders.map((o) => guestApi('/guest/orders/' + o.id, {}, token))
      );
      setOrders(next);
    };
    const timer = setInterval(() => refresh().catch(() => {}), 4000);
    return () => clearInterval(timer);
  }, [token, orders.map((o) => o.id).join(',')]);
  async function send() {
    setBusy(true);
    setError('');
    try {
      const key = sessionStorage.getItem(storageKey + '.request') || crypto.randomUUID();
      sessionStorage.setItem(storageKey + '.request', key);
      const order = await guestApi('/guest/orders', {
        method: 'POST',
        headers: { 'Idempotency-Key': key },
        body: {
          table_id: tableId,
          items: cart.map(({ product, quantity, option_ids }) => ({
            product_id: product.id, quantity, option_ids,
          })),
        },
      }, token);
      setOrders((old) => [order, ...old]);
      sessionStorage.removeItem(storageKey + '.request');
      setCart([]);
    } catch (e) {
      if (e.code === 'GUEST_UNAUTHORIZED') {
        sessionStorage.removeItem(storageKey);
        setToken('');
      }
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function changeItem(orderId, itemId, quantity) {
    setError('');
    try {
      const changed = await guestApi(
        '/guest/orders/' + orderId + '/items/' + itemId,
        { method: 'PATCH', body: { quantity } }, token
      );
      setOrders((old) => old.map((o) => o.id === orderId ? changed : o));
    } catch (e) { setError(e.message); }
  }
  async function cancelRequest(orderId) {
    setError('');
    try {
      const changed = await guestApi(
        '/guest/orders/' + orderId + '/cancel', { method: 'POST' }, token
      );
      setOrders((old) => old.map((o) => o.id === orderId ? changed : o));
    } catch (e) { setError(e.message); }
  }
  const categoryNames = new Map(categories.map((category) => [category.id, category.name]));
  const query = searchable(search.trim());
  const visibleProducts = products.filter((product) =>
    searchable(product.name).includes(query)
  );
  return (
    <main className="guest-page">
      <Brand />
      <h1>Gọi món tại bàn</h1>
      {!token ? <p className="panel">Đang mở thực đơn của bàn…</p> : (
        <>
          <p>Chọn món rồi gửi yêu cầu. Nhân viên sẽ xác nhận trước khi pha chế.</p>
          <div className="input-icon guest-search">
            <Search aria-hidden="true" />
            <input aria-label="Tìm món" type="search" placeholder="Tìm theo tên món"
              value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className="guest-grid">
            {visibleProducts.map((product) => (
              <article className="panel guest-product" key={product.id}>
                <ProductPhoto product={product} category={categoryNames.get(product.category_id)} />
                <div className="guest-product-details">
                  <small>{categoryNames.get(product.category_id)}</small>
                  <h3>{product.name}</h3>
                  {product.description && <p>{product.description}</p>}
                  <b>{money(product.base_price)}</b>
                </div>
                <button className="secondary" disabled={busy} onClick={() => setCart((old) => [
                  ...old, { product, quantity: 1, option_ids: [] },
                ])}>Thêm món</button>
              </article>
            ))}
          </div>
          {!visibleProducts.length && <p className="muted" role="status">
            {products.length ? 'Không tìm thấy món phù hợp.' : 'Đang tải thực đơn…'}
          </p>}
          <section className="panel">
            <h2>Phiếu gọi món ({cart.length})</h2>
            {cart.map((item, index) => (
              <div key={index} className="guest-cart-line">
                <b>{item.product.name}</b>
                <select value={item.option_ids.find((id) => item.product.options.find((o) => o.id === id && o.type === 'size')) || ''}
                  onChange={(e) => setCart((old) => old.map((v, i) => i === index ? {
                    ...v, option_ids: [...v.option_ids.filter((id) => !v.product.options.some((o) => o.id === id && o.type === 'size')), ...(e.target.value ? [e.target.value] : [])],
                  } : v))}>
                  <option value="">Size mặc định</option>
                  {item.product.options.filter((o) => o.type === 'size').map((o) =>
                    <option key={o.id} value={o.id}>{o.name} (+{money(o.extra_price)})</option>)}
                </select>
                {item.product.options.filter((o) => o.type !== 'size').map((o) =>
                  <label key={o.id}><input type="checkbox" checked={item.option_ids.includes(o.id)}
                    onChange={(e) => setCart((old) => old.map((v, i) => i === index ? {
                      ...v, option_ids: e.target.checked ? [...v.option_ids, o.id] : v.option_ids.filter((id) => id !== o.id),
                    } : v))} />{o.name} (+{money(o.extra_price)})</label>)}
                <input type="number" min="1" max="1000" value={item.quantity}
                  onChange={(e) => setCart((old) => old.map((v, i) => i === index ? { ...v, quantity: Number(e.target.value) } : v))} />
                <button className="secondary" onClick={() => setCart((old) => old.filter((_, i) => i !== index))}>Bỏ</button>
              </div>
            ))}
            <button className="primary wide" disabled={busy || !cart.length} onClick={send}>
              {busy ? 'Đang gửi…' : 'Gửi yêu cầu'}</button>
          </section>
          <section className="panel"><h2>Đơn đã gửi</h2>
            {orders.map((o) => <div key={o.id} className="guest-order">
              <b>#{o.id.slice(0, 6)} · {o.status} · {money(o.subtotal)}</b>
              {o.items.map((item) => <div key={item.id} className="guest-cart-line">
                <span>{item.product_name} · {item.quantity} × {money(item.unit_price)}</span>
                {o.status === 'AWAITING_APPROVAL' && <>
                  <button className="secondary" disabled={item.quantity >= 1000}
                    onClick={() => changeItem(o.id, item.id, item.quantity + 1)}>+</button>
                  <button className="secondary" disabled={item.quantity === 1 && o.items.length === 1}
                    onClick={() => changeItem(o.id, item.id, item.quantity - 1)}>-</button>
                </>}
              </div>)}
              {o.status === 'AWAITING_APPROVAL' &&
                <button className="secondary" onClick={() => cancelRequest(o.id)}>Hủy yêu cầu</button>}
            </div>)}
          </section>
        </>
      )}
      <ErrorLine text={error} />
    </main>
  );
}
