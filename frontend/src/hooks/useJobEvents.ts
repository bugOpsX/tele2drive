import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

function buildWsUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL as string | undefined;
  if (configured && configured.length > 0) {
    return `${configured.replace(/^http/, "ws")}/api/v1/ws/jobs`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/api/v1/ws/jobs`;
}

/**
 * Subscribes to live backend job events over WebSocket and invalidates
 * TanStack Query caches immediately when jobs progress, complete, or fail.
 */
export function useJobEvents(enabled: boolean): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!enabled || typeof WebSocket === "undefined") return;

    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let stopped = false;

    const connect = () => {
      if (stopped) return;
      try {
        socket = new WebSocket(buildWsUrl());
      } catch {
        return;
      }

      socket.onmessage = () => {
        void queryClient.invalidateQueries({ queryKey: ["jobs"] });
        void queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
        void queryClient.invalidateQueries({ queryKey: ["files"] });
      };

      socket.onclose = () => {
        if (!stopped) {
          reconnectTimer = setTimeout(connect, 4000);
        }
      };

      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();

    return () => {
      stopped = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [enabled, queryClient]);
}
