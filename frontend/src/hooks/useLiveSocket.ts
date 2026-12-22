import { useEffect, useRef, useState } from "react";
import { API_BASE_URL, api } from "../lib/api";

export interface LiveEventMessage {
  type: "event.created" | "incident.updated" | "sensor.reading" | "plan.updated";
  data: Record<string, unknown>;
}

export function useLiveSocket(
  token: string | null,
  onMessage: (msg: LiveEventMessage) => void,
) {
  const [connected, setConnected] = useState(false);
  const onMessageRef = useRef(onMessage);
  onMessageRef.current = onMessage;

  useEffect(() => {
    if (!token) {
      setConnected(false);
      return;
    }

    let cancelled = false;
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;

    async function connect() {
      if (cancelled || !token) return;
      try {
        // Use single-use ticket (B4.3) so JWT stays out of WebSocket query logs
        const { ticket } = await api.issueWsTicket(token);
        if (cancelled) return;
        const wsBase = API_BASE_URL.replace(/^http/, "ws");
        ws = new WebSocket(`${wsBase}/ws/live?ticket=${encodeURIComponent(ticket)}`);

        ws.onopen = () => {
          if (!cancelled) setConnected(true);
        };
        ws.onmessage = (evt) => {
          try {
            const parsed = JSON.parse(String(evt.data)) as LiveEventMessage;
            if (parsed?.type && parsed?.data) {
              onMessageRef.current(parsed);
            }
          } catch {
            // ignore malformed frame
          }
        };
        ws.onclose = () => {
          if (!cancelled) {
            setConnected(false);
            retryTimer = window.setTimeout(() => void connect(), 4000);
          }
        };
        ws.onerror = () => {
          ws?.close();
        };
      } catch {
        if (!cancelled) {
          setConnected(false);
          retryTimer = window.setTimeout(() => void connect(), 5000);
        }
      }
    }

    void connect();
    return () => {
      cancelled = true;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [token]);

  return connected;
}
