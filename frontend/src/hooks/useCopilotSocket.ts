import { useEffect, useRef, useState } from 'react';
import type { WsEvent } from '../types';

export type WsStatus = 'connecting' | 'connected' | 'disconnected';

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 15000;
const PING_INTERVAL_MS = 20000;
const PONG_TIMEOUT_MS = 8000;

export function useCopilotSocket(onEvent: (event: WsEvent) => void): WsStatus {
  const [status, setStatus] = useState<WsStatus>('connecting');
  const handlerRef = useRef(onEvent);
  handlerRef.current = onEvent;

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let pongTimeout: number | null = null;
    let attempt = 0;
    let disposed = false;

    const clearHeartbeat = () => {
      if (pingTimer) {
        window.clearInterval(pingTimer);
        pingTimer = null;
      }
      if (pongTimeout) {
        window.clearTimeout(pongTimeout);
        pongTimeout = null;
      }
    };

    const scheduleReconnect = () => {
      if (disposed) return;
      const expDelay = Math.min(BASE_DELAY_MS * Math.pow(2, attempt), MAX_DELAY_MS);
      const jitter = Math.floor(Math.random() * 400);
      attempt += 1;
      reconnectTimer = window.setTimeout(connect, expDelay + jitter);
    };

    const connect = () => {
      if (disposed) return;
      setStatus('connecting');
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsUrl = `${protocol}//${window.location.host}/ws/copilot`;
      ws = new WebSocket(wsUrl);

      ws.onopen = () => {
        if (disposed) return;
        attempt = 0;
        setStatus('connected');
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'PING' }));
            if (pongTimeout) window.clearTimeout(pongTimeout);
            pongTimeout = window.setTimeout(() => {
              ws?.close();
            }, PONG_TIMEOUT_MS);
          }
        }, PING_INTERVAL_MS);
      };

      ws.onmessage = (msg) => {
        try {
          const parsed = JSON.parse(msg.data) as WsEvent;
          if (parsed.type === 'PONG') {
            if (pongTimeout) {
              window.clearTimeout(pongTimeout);
              pongTimeout = null;
            }
            return;
          }
          handlerRef.current(parsed);
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        clearHeartbeat();
        if (disposed) return;
        setStatus('disconnected');
        scheduleReconnect();
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      clearHeartbeat();
      ws?.close();
    };
  }, []);

  return status;
}
