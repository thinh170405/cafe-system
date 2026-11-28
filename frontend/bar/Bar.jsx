import React, { useRef, useState } from 'react';
import { Coffee, Check, Clock, Play, RefreshCw } from 'lucide-react';
import { api, shortId, time } from '../api';
import { useData } from '../hooks';
import { Empty, ErrorLine } from '../ui';

export function Bar({ tables, revision, reload }) {
  const cache = useRef(new Map());
  const [pending, setPending] = useState({}),
    [error, setError] = useState('');
  const data = useData(
    'bar',
    async () => {
      const groups = await Promise.all(
        ['CONFIRMED', 'PREPARING'].map((s) => api('/orders?status=' + s))
      );
      const summaries = [
        ...new Map(groups.flat().map((o) => [o.id, o])).values(),
      ];
      const activeIds = new Set(summaries.map((o) => o.id));
      for (const id of cache.current.keys())
        if (!activeIds.has(id)) cache.current.delete(id);
      const rows = [];
      for (let i = 0; i < summaries.length; i += 8) {
        const batch = await Promise.all(
          summaries.slice(i, i + 8).map(async (o) => {
            const old = cache.current.get(o.id);
            if (old?.updated_at === o.updated_at) return old;
            const detail = await api('/orders/' + o.id);
            cache.current.set(o.id, detail);
            return detail;
          })
        );
        rows.push(...batch);
      }
      return rows.sort((a, b) => a.created_at.localeCompare(b.created_at));
    },
    revision
  );
  async function change(o) {
    setError('');
    setPending((prev) => ({ ...prev, [o.id]: true }));
    try {
      await api('/orders/' + o.id + '/status', {
        method: 'PATCH',
        body: { status: o.status === 'CONFIRMED' ? 'PREPARING' : 'READY' },
      });
      reload();
    } catch (e) {
      setError(e.message);
      reload();
    } finally {
      setPending((prev) => ({ ...prev, [o.id]: false }));
    }
  }
  return (
    <>
      <div className="section-head">
        <div>
          <h1>Quầy pha chế</h1>
          <p>Phiếu chờ lâu nhất được xếp trước.</p>
        </div>
        <button className="secondary" onClick={reload}>
          <RefreshCw size={16} />
          Làm mới
        </button>
      </div>
      <ErrorLine text={data.error || error} />
      <div className="board">
        {[
          ['CONFIRMED', 'Chờ pha', Clock],
          ['PREPARING', 'Đang pha', Coffee],
        ].map(([state, label, Icon]) => {
          const rows = (data.data || []).filter((o) => o.status === state);
          return (
            <section key={state} className={'lane lane-' + state}>
              <div className="lane-head">
                <Icon size={20} />
                <h2>{label}</h2>
                <span>{rows.length}</span>
              </div>
              {!rows.length && (
                <Empty>
                  {!data.data
                    ? 'Đang tải phiếu…'
                    : 'Chưa có phiếu ' + label.toLowerCase() + '.'}
                </Empty>
              )}
              {rows.map((o) => (
                <article
                  className="ticket"
                  key={o.id}
                  aria-label={'Phiếu ' + shortId(o.id)}
                >
                  <div className="panel-head">
                    <h3>
                      {tables.find((t) => t.id === o.table_id)?.name || 'Bàn'}
                    </h3>
                    <small>
                      #{shortId(o.id)} · {time(o.created_at)}
                    </small>
                  </div>
                  {o.items.map((i) => (
                    <div className="item-line" key={i.id}>
                      <span className="quantity">{i.quantity}×</span>
                      <div>
                        <b>{i.product_name}</b>
                        <small>
                          {[...i.options_json.map((x) => x.name), i.note]
                            .filter(Boolean)
                            .join(' · ')}
                        </small>
                      </div>
                    </div>
                  ))}
                  {o.note && <p>{o.note}</p>}
                  <button
                    className="primary wide"
                    disabled={pending[o.id]}
                    onClick={() => change(o)}
                  >
                    {state === 'CONFIRMED' ? (
                      <Play size={16} />
                    ) : (
                      <Check size={16} />
                    )}{' '}
                    {state === 'CONFIRMED' ? 'Bắt đầu pha' : 'Xong'}
                  </button>
                </article>
              ))}
            </section>
          );
        })}
      </div>
    </>
  );
}
