import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

function renderApp() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <App />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("App auth gating and shell", () => {
  beforeEach(() => {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation(() => ({
        matches: false,
        media: "",
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
  });

  it("shows initial owner setup page when not initialized", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ initialized: false, authenticated: false, user: null, csrf_token: null }),
      })
    );
    renderApp();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Create Owner Account/i })).toBeInTheDocument();
    });
  });

  it("shows login page when initialized but unauthenticated", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ initialized: true, authenticated: false, user: null, csrf_token: null }),
      })
    );
    renderApp();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Sign In/i })).toBeInTheDocument();
    });
  });

  it("renders navigation and displays healthy backend status when authenticated", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/api/v1/auth/status")) {
          if (url.includes("/api/v1/dashboard/summary")) {
          return {
            ok: true,
            json: async () => ({
              total_indexed_files: 0,
              total_indexed_bytes: 0,
              chunked_files_count: 0,
              single_files_count: 0,
              active_uploads: 0,
              active_downloads: 0,
              failed_jobs: 0,
              telegram_connected: false,
              telegram_is_premium: false,
              telegram_max_upload_bytes: null,
              default_channel_title: null,
              recent_files: [],
            }),
          };
        }
        return {
            ok: true,
            json: async () => ({
              initialized: true,
              authenticated: true,
              user: {
                id: "00000000-0000-0000-0000-000000000001",
                email: "owner@example.com",
                role: "owner",
                is_active: true,
                created_at: "2026-12-31T00:00:00Z",
              },
              csrf_token: "test-csrf",
            }),
          };
        }
        if (url.includes("/api/v1/dashboard/summary")) {
          return {
            ok: true,
            json: async () => ({
              total_indexed_files: 0,
              total_indexed_bytes: 0,
              chunked_files_count: 0,
              single_files_count: 0,
              active_uploads: 0,
              active_downloads: 0,
              failed_jobs: 0,
              telegram_connected: false,
              telegram_is_premium: false,
              telegram_max_upload_bytes: null,
              default_channel_title: null,
              recent_files: [],
            }),
          };
        }
        return {
          ok: true,
          json: async () => ({
            status: "ok",
            app: "Telegram Drive",
            environment: "test",
            database: "ok",
            redis: "ok",
          }),
        };
      })
    );

    renderApp();

    await waitFor(() => {
      expect(screen.getAllByText("Telegram Drive").length).toBeGreaterThan(0);
      expect(screen.getByRole("link", { name: /My Files/i })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Telegram Connection/i })).toBeInTheDocument();
      expect(screen.getByText("Operational")).toBeInTheDocument();
    });
  });
});
