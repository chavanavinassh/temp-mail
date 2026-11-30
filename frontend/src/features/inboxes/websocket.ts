import type { MessageSummary } from '../messages/types';

export function createInboxWebSocket(
  inboxId: string,
  token: string,
  onMessage: (event: { event: string; data: MessageSummary }) => void,
  onStatusChange?: (status: 'connected' | 'reconnecting' | 'disconnected') => void,
): () => void {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const defaultBase = `${protocol}//${window.location.host}`;
  const wsBase = (import.meta.env.VITE_WS_URL as string | undefined) || defaultBase;
  const wsUrl = `${wsBase}/api/v1/ws/inboxes/${inboxId}?token=${encodeURIComponent(token)}`;

  let ws: WebSocket | null = null;
  let isClosed = false;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

  function connect() {
    if (isClosed) return;
    try {
      ws = new WebSocket(wsUrl);
      onStatusChange?.('reconnecting');

      ws.onopen = () => {
        onStatusChange?.('connected');
      };

      ws.onmessage = (event) => {
        try {
          const parsed = JSON.parse(event.data);
          onMessage(parsed);
        } catch {
          // ignore non-json ping/pong
        }
      };

      ws.onclose = () => {
        onStatusChange?.('disconnected');
        if (!isClosed) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };

      ws.onerror = () => {
        ws?.close();
      };
    } catch {
      onStatusChange?.('disconnected');
      if (!isClosed) {
        reconnectTimer = setTimeout(connect, 3000);
      }
    }
  }

  connect();

  return () => {
    isClosed = true;
    if (reconnectTimer) clearTimeout(reconnectTimer);
    ws?.close();
  };
}
