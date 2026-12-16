import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

class MockEventSource {
  static instances: MockEventSource[] = [];
  private listeners = new Map<string, (event: MessageEvent<string>) => void>();
  close = vi.fn();
  onerror: (() => void) | null = null;

  constructor(readonly url: string) {
    MockEventSource.instances.push(this);
  }

  addEventListener(event: string, listener: (event: MessageEvent<string>) => void) {
    this.listeners.set(event, listener);
  }

  emit(event: string, data: string) {
    this.listeners.get(event)?.(new MessageEvent(event, { data }));
  }
}

describe("App", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    MockEventSource.instances = [];
  });

  it("renders full snapshots received from both event streams", async () => {
    vi.stubGlobal("EventSource", MockEventSource);

    render(<App />);
    await act(async () => {
      MockEventSource.instances[0].emit(
        "agents",
        JSON.stringify({ agents: [{ name: "planner", reachable: true, skills: [] }] }),
      );
      MockEventSource.instances[1].emit(
        "tasks",
        JSON.stringify({ tasks: [{ id: "t1", agent: "planner", kind: "send_message", state: "completed", text: "done", created_at: 0, updated_at: 0 }] }),
      );
    });

    expect(screen.getByText("A2A Bridge Dashboard")).toBeInTheDocument();
    expect(screen.getAllByText("planner", { ignore: "option" })).toHaveLength(2);
    expect(screen.getByText("done")).toBeInTheDocument();
  });

  it("filters activity overview and task list by agent", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    render(<App />);
    await act(async () => {
      MockEventSource.instances[0].emit("agents", JSON.stringify({ agents: [{ name: "alpha", reachable: true }, { name: "beta", reachable: true }] }));
      MockEventSource.instances[1].emit("tasks", JSON.stringify({ tasks: [
        { id: "a", agent: "alpha", kind: "send_message", state: "completed", text: "alpha job", created_at: 1, updated_at: 1 },
        { id: "b", agent: "beta", kind: "send_message", state: "completed", text: "beta job", created_at: 1, updated_at: 1 },
      ] }));
    });
    expect(screen.getByText("alpha job")).toBeInTheDocument();
    expect(screen.getByText("beta job")).toBeInTheDocument();

    fireEvent.change(screen.getAllByLabelText("Agent")[0], { target: { value: "alpha" } });

    expect(screen.getByText("alpha job")).toBeInTheDocument();
    expect(screen.queryByText("beta job")).not.toBeInTheDocument();
    expect(screen.getByText("1 of 2 recent")).toBeInTheDocument();
  });

  it("uses mock snapshots without opening live event streams when enabled", () => {
    vi.stubEnv("VITE_USE_MOCK_DATA", "true");
    vi.stubGlobal("EventSource", MockEventSource);

    render(<App />);

    expect(screen.getByRole("heading", { name: "Release coordinator" })).toBeInTheDocument();
    expect(screen.getByText("Mock data")).toBeInTheDocument();
    expect(MockEventSource.instances).toHaveLength(0);
  });

  it("live mode: clicking the card toggle posts the new state and the stream update dims the card", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    const fetchSpy = vi.fn().mockResolvedValue(new Response("{}"));
    vi.stubGlobal("fetch", fetchSpy);
    render(<App />);
    await act(async () => {
      MockEventSource.instances[0].emit("agents", JSON.stringify({ agents: [{ name: "alpha", reachable: true, enabled: true }] }));
      MockEventSource.instances[1].emit("tasks", JSON.stringify({ tasks: [] }));
    });

    fireEvent.click(screen.getByRole("switch", { name: "alpha active" }));

    expect(fetchSpy).toHaveBeenCalledWith("/api/agents/alpha/enabled", expect.objectContaining({ method: "POST", body: JSON.stringify({ enabled: false }) }));
    await act(async () => {
      MockEventSource.instances[0].emit("agents", JSON.stringify({ agents: [{ name: "alpha", reachable: false, enabled: false }] }));
    });
    expect(screen.getByRole("switch", { name: "alpha active" })).toHaveAttribute("aria-checked", "false");
    expect(screen.getByText("Inactive")).toBeInTheDocument();
  });

  it("toggles an agent locally in demo mode without calling the API", () => {
    vi.stubEnv("VITE_USE_MOCK_DATA", "true");
    vi.stubGlobal("EventSource", MockEventSource);
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    render(<App />);

    const toggle = screen.getByRole("switch", { name: "Code reviewer active" });
    expect(toggle).toHaveAttribute("aria-checked", "true");
    fireEvent.click(toggle);

    expect(screen.getByRole("switch", { name: "Code reviewer active" })).toHaveAttribute("aria-checked", "false");
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("filters task creation by local date and grouping, and updates status counts", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    render(<App />);

    await act(async () => {
      MockEventSource.instances[1].emit("tasks", JSON.stringify({ tasks: [
        { id: "t1", agent: "planner", kind: "send_message", state: "working", text: "one", created_at: new Date(2026, 2, 2, 12).getTime() / 1000, updated_at: 0 },
        { id: "t2", agent: "planner", kind: "send_message", state: "completed", text: "two", created_at: new Date(2026, 2, 3, 12).getTime() / 1000, updated_at: 0 },
        { id: "t3", agent: "planner", kind: "send_message", state: "working", text: "three", created_at: new Date(2026, 3, 1, 12).getTime() / 1000, updated_at: 0 },
      ] }));
    });

    const overview = screen.getByRole("region", { name: "Activity overview" });
    const history = screen.getByRole("region", { name: "Task activity" });
    expect(overview.compareDocumentPosition(history) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-03-02T12:00" } });
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-04-01T11:59" } });
    let bars = within(screen.getByRole("list", { name: "Tasks created by day" })).getAllByRole("listitem");
    expect(bars).toHaveLength(31);
    expect(overview.querySelector(".activity-chart polyline")).toBeInTheDocument();
    expect(bars[0].querySelector(".activity-point")).toBeInTheDocument();
    expect(bars[0]).toHaveAccessibleName(/1 task$/);
    expect(bars[1]).toHaveAccessibleName(/1 task$/);
    expect(bars[30]).toHaveAccessibleName(/0 tasks$/);
    fireEvent.change(screen.getByLabelText("Group by"), { target: { value: "week" } });
    bars = within(screen.getByRole("list", { name: "Tasks created by week" })).getAllByRole("listitem");
    expect(bars[0]).toHaveAccessibleName(/2 tasks$/);
    fireEvent.change(screen.getByLabelText("Group by"), { target: { value: "month" } });
    bars = within(screen.getByRole("list", { name: "Tasks created by month" })).getAllByRole("listitem");
    expect(bars).toHaveLength(2);
    expect(bars[0]).toHaveAccessibleName(/2 tasks$/);
    expect(bars[1]).toHaveAccessibleName(/0 tasks$/);
    expect(within(overview).getByText("working").nextElementSibling).toHaveTextContent("2");
    expect(within(overview).getByText("completed").nextElementSibling).toHaveTextContent("1");

    await act(async () => {
      MockEventSource.instances[1].emit("tasks", JSON.stringify({ tasks: [] }));
    });
    expect(within(overview).getByText("No task activity yet.")).toBeInTheDocument();
    expect(bars[0]).toHaveAccessibleName(/0 tasks$/);
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-03-01T00:00" } });
    expect(within(overview).getByText(/Choose a valid date range/)).toBeInTheDocument();
  });

  it("applies period presets and switches to custom for manually edited dates", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 2, 31, 12, 30));
    vi.stubEnv("VITE_USE_MOCK_DATA", "true");
    render(<App />);

    const period = screen.getByLabelText("Period");
    const from = screen.getByLabelText("From");
    const to = screen.getByLabelText("To");
    expect(period).toHaveValue("7d");
    expect(from).toHaveValue("2026-03-24T12:30");
    expect(to).toHaveValue("2026-03-31T12:30");

    fireEvent.change(period, { target: { value: "1d" } });
    expect(from).toHaveValue("2026-03-30T12:30");
    fireEvent.change(period, { target: { value: "1m" } });
    expect(from).toHaveValue("2026-02-28T12:30");
    fireEvent.change(period, { target: { value: "this-month" } });
    expect(from).toHaveValue("2026-03-01T00:00");
    fireEvent.change(from, { target: { value: "2026-03-02T00:00" } });
    expect(period).toHaveValue("custom");
  });

  it("updates each agent's task count when a task snapshot changes", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    render(<App />);

    await act(async () => {
      MockEventSource.instances[0].emit("agents", JSON.stringify({ agents: [
        { name: "planner", reachable: true, skills: [] },
        { name: "worker", reachable: true, skills: [] },
      ] }));
      MockEventSource.instances[1].emit("tasks", JSON.stringify({ tasks: [
        { id: "t1", agent: "planner", source: "planner", destination: "worker", kind: "send_message", state: "completed", text: "done", created_at: 0, updated_at: 0 },
      ] }));
    });
    expect(screen.getByRole("article", { name: "worker" })).toHaveTextContent("1 task");
    expect(screen.getByRole("article", { name: "planner" })).toHaveTextContent("0 tasks");

    await act(async () => {
      MockEventSource.instances[1].emit("tasks", JSON.stringify({ tasks: [
        { id: "t1", agent: "planner", kind: "send_message", state: "completed", text: "done", created_at: 0, updated_at: 0 },
        { id: "t2", agent: "planner", source: "worker", kind: "send_message", state: "completed", text: "done", created_at: 0, updated_at: 0 },
      ] }));
    });
    expect(screen.getByRole("article", { name: "worker" })).toHaveTextContent("1 task");
    expect(screen.getByRole("article", { name: "planner" })).toHaveTextContent("1 task");
  });

  it("labels live data regions and clears their loading state after a snapshot", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    render(<App />);

    expect(screen.getByRole("status", { name: "Loading agents" })).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Loading task activity" })).toBeInTheDocument();

    await act(async () => {
      MockEventSource.instances[0].emit("agents", JSON.stringify({ agents: [] }));
      MockEventSource.instances[1].emit("tasks", JSON.stringify({ tasks: [] }));
    });

    expect(screen.getByRole("region", { name: "Agents" })).toHaveAttribute("aria-busy", "false");
    expect(screen.getByRole("region", { name: "Task activity" })).toHaveAttribute("aria-busy", "false");
  });

  it("reports a disconnected stream instead of loading indefinitely", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    render(<App />);

    await act(async () => {
      MockEventSource.instances[0].onerror?.();
    });

    expect(screen.queryByRole("status", { name: "Loading agents" })).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Live update connection lost.");
    expect(screen.getByText("Reconnecting")).toBeInTheDocument();
  });

  it("shows a jump-to-top control after scrolling and returns to the top", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    const scrollTo = vi.fn();
    vi.stubGlobal("scrollTo", scrollTo);
    Object.defineProperty(window, "scrollY", { configurable: true, value: 0, writable: true });
    render(<App />);

    expect(screen.queryByRole("button", { name: "Jump to top" })).not.toBeInTheDocument();

    await act(async () => {
      window.scrollY = 300;
      window.dispatchEvent(new Event("scroll"));
    });
    expect(screen.queryByRole("button", { name: "Jump to top" })).not.toBeInTheDocument();

    await act(async () => {
      window.scrollY = 400;
      window.dispatchEvent(new Event("scroll"));
    });

    screen.getByRole("button", { name: "Jump to top" }).click();
    expect(scrollTo).toHaveBeenCalledWith({ top: 0, behavior: "smooth" });
  });

  it("respects reduced-motion preferences when returning to the top", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    const scrollTo = vi.fn();
    vi.stubGlobal("scrollTo", scrollTo);
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true }));
    Object.defineProperty(window, "scrollY", { configurable: true, value: 400, writable: true });
    render(<App />);

    await act(async () => window.dispatchEvent(new Event("scroll")));
    screen.getByRole("button", { name: "Jump to top" }).click();

    expect(scrollTo).toHaveBeenCalledWith({ top: 0, behavior: "auto" });
  });

  it("registers one jump-to-top scroll listener and removes it on unmount", () => {
    vi.stubGlobal("EventSource", MockEventSource);
    const addEventListener = vi.spyOn(window, "addEventListener");
    const removeEventListener = vi.spyOn(window, "removeEventListener");
    const { unmount } = render(<App />);

    const jumpListeners = () => addEventListener.mock.calls.filter(([event, , options]) => event === "scroll" && (options as AddEventListenerOptions).passive);
    expect(jumpListeners()).toHaveLength(1);
    act(() => window.dispatchEvent(new Event("scroll")));
    expect(jumpListeners()).toHaveLength(1);
    unmount();
    expect(removeEventListener).toHaveBeenCalledWith("scroll", jumpListeners()[0][1]);
  });

  it("ignores malformed events, reports errors, and closes streams on unmount", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    const { unmount } = render(<App />);

    await act(async () => {
      MockEventSource.instances[0].emit("agents", "not json");
      MockEventSource.instances[1].onerror?.();
    });

    expect(screen.getByText("Invalid live update payload.")).toBeInTheDocument();
    expect(screen.getByText("Live update connection lost.")).toBeInTheDocument();
    unmount();
    expect(MockEventSource.instances.map((source) => source.close)).toEqual([
      expect.any(Function),
      expect.any(Function),
    ]);
    expect(MockEventSource.instances[0].close).toHaveBeenCalledOnce();
    expect(MockEventSource.instances[1].close).toHaveBeenCalledOnce();
  });
});

