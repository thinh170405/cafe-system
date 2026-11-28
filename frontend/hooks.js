import { useCallback, useEffect, useRef, useState } from 'react';
import { api, renew, session } from './api';

export function useData(key, loader, revision = 0) {
  const load = useRef(loader);
  const refresh = useRef(null);
  load.current = loader;
  const [result, setResult] = useState({ key: null, data: null, error: '' });
  useEffect(() => {
    if (!key) return;
    let alive = true;
    let loading = false;
    let queued = false;
    async function read() {
      if (loading) {
        queued = true;
        return;
      }
      loading = true;
      do {
        queued = false;
        try {
          const data = await load.current();
          if (alive) setResult({ key, data, error: '' });
        } catch (error) {
          if (alive)
            setResult((prev) => ({
              key,
              data: prev.key === key ? prev.data : null,
              error: error.message,
            }));
        }
      } while (alive && queued);
      loading = false;
    }
    refresh.current = read;
    return () => {
      alive = false;
      refresh.current = null;
    };
  }, [key]);
  useEffect(() => {
    refresh.current?.();
  }, [key, revision]);
  return result.key === key ? result : { data: null, error: '' };
}

export function useFeed(channel) {
  const [revision, setRevision] = useState(0);
  const [live, setLive] = useState(false);
  const [notices, setNotices] = useState([]);
  const reload = useCallback(() => setRevision((x) => x + 1), []);
  useEffect(() => {
    let active = true,
      socket,
      retry,
      delay = 1000,
      timer,
      refreshTimer;
    setNotices([]);
    const collect = (rows) =>
      setNotices((prev) => {
        const map = new Map([...prev, ...rows].map((n) => [n.event_id, n]));
        return [...map.values()]
          .sort((a, b) => b.occurred_at.localeCompare(a.occurred_at))
          .slice(0, 50);
      });
    const scheduleRefresh = () => {
      if (!refreshTimer)
        refreshTimer = setTimeout(() => {
          refreshTimer = null;
          if (active) reload();
        }, 180);
    };
    async function connect() {
      const token = session()?.access_token;
      if (!active || !token) return;
      const url = new URL('/api/notifications/ws', location.origin);
      url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
      url.searchParams.set('channel', channel);
      url.searchParams.set('token', token);
      socket = new WebSocket(url);
      socket.onopen = () => {
        if (!active) return;
        setLive(true);
        delay = 1000;
        scheduleRefresh();
        api('/notifications/recent?channel=' + channel)
          .then((rows) => {
            if (active) collect(rows);
          })
          .catch(() => {});
      };
      socket.onmessage = (e) => {
        if (!active) return;
        try {
          collect([JSON.parse(e.data)]);
          scheduleRefresh();
        } catch {}
      };
      socket.onclose = async (e) => {
        if (!active) return;
        setLive(false);
        if (e.code === 1008) {
          try {
            await renew();
          } catch {}
        }
        if (active) {
          retry = setTimeout(connect, delay);
          delay = Math.min(delay * 2, 15000);
        }
      };
    }
    connect();
    timer = setInterval(() => {
      if (document.visibilityState === 'visible') reload();
    }, 6000);
    window.addEventListener('focus', reload);
    return () => {
      active = false;
      clearTimeout(retry);
      clearTimeout(refreshTimer);
      clearInterval(timer);
      window.removeEventListener('focus', reload);
      socket?.close();
    };
  }, [channel, reload]);
  return { live, notices, revision, reload };
}
