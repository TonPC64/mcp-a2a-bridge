import { useEffect, useState } from "react";
import { ActivityOverview } from "./ActivityOverview";
import { AgentList, type Agent } from "./AgentList";
import { mockAgents, mockTasks } from "./mockDashboardData";
import { TaskList, type TaskActivity } from "./TaskList";
import { useEventSource } from "./useEventSource";

const involves = (task: TaskActivity, name: string) => [task.agent, task.source, task.destination].includes(name);

function AgentFilter({ names, value, onChange }: { names: string[]; value: string; onChange: (value: string) => void }) {
  return <label className="agent-filter">Agent <select value={value} onChange={(event) => onChange(event.target.value)}>
    <option value="">All agents</option>
    {names.map((name) => <option key={name} value={name}>{name}</option>)}
  </select></label>;
}

export default function App() {
  const [showJumpToTop, setShowJumpToTop] = useState(false);
  const [agentFilter, setAgentFilter] = useState("");
  const [demoAgents, setDemoAgents] = useState(mockAgents);
  const useMockData = import.meta.env.VITE_USE_MOCK_DATA === "true";
  const agents = useEventSource<{ agents: Agent[] }>("/api/agents/events", "agents", useMockData ? { agents: demoAgents } : undefined);
  const tasks = useEventSource<{ tasks: TaskActivity[] }>("/api/tasks/events", "tasks", useMockData ? { tasks: mockTasks } : undefined);
  const reconnecting = Boolean(agents.error || tasks.error);
  const agentItems = useMockData ? demoAgents : agents.data?.agents;
  const agentsLoading = agents.data === null && !agents.error;
  const tasksLoading = tasks.data === null && !tasks.error;
  const allTasks = tasks.data?.tasks ?? [];
  const filterNames = [...new Set([...(agentItems ?? []).map((agent) => agent.name), ...allTasks.flatMap((task) => [task.agent, task.source, task.destination])])]
    .filter((name): name is string => Boolean(name)).sort((a, b) => a.localeCompare(b));
  const visibleTasks = agentFilter ? allTasks.filter((task) => involves(task, agentFilter)) : allTasks;
  const filter = <AgentFilter names={filterNames} value={agentFilter} onChange={setAgentFilter} />;

  useEffect(() => {
    const updateJumpToTop = () => setShowJumpToTop(window.scrollY > 300);
    updateJumpToTop();
    window.addEventListener("scroll", updateJumpToTop, { passive: true });
    return () => window.removeEventListener("scroll", updateJumpToTop);
  }, []);

  return (
    <main className="dashboard-shell">
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">Live operations</p>
          <h1>A2A Bridge Dashboard</h1>
          <p className="lede">A clear view of your connected agents and the work moving between them.</p>
        </div>
        <p className={`live-indicator${reconnecting ? " reconnecting" : ""}`}><span aria-hidden="true" />{reconnecting ? "Reconnecting" : useMockData ? "Mock data" : "Live updates"}</p>
      </header>

      <section className="glass-panel" aria-labelledby="agents-heading" aria-busy={agentsLoading}>
        <div className="section-heading">
          <div>
            <p className="eyebrow">Directory</p>
            <h2 id="agents-heading">Agents</h2>
          </div>
          {agentItems && <span className="item-count">{agentItems.length} configured</span>}
        </div>
        {agents.error && <p className="error" role="alert">{agents.error}</p>}
        {agentsLoading ? <p className="loading-state" role="status" aria-label="Loading agents">Loading agents<span aria-hidden="true">…</span></p> : agentItems && <AgentList agents={agentItems} tasks={tasks.data?.tasks} onToggle={useMockData ? (name, enabled) => setDemoAgents((list) => list.map((agent) => agent.name === name ? { ...agent, enabled } : agent)) : undefined} />}
      </section>

      <section className="glass-panel" aria-labelledby="overview-heading" aria-busy={tasksLoading}>
        <div className="section-heading">
          <div>
            <p className="eyebrow">Recent activity</p>
            <h2 id="overview-heading">Activity overview</h2>
          </div>
          {filter}
        </div>
        {tasksLoading ? <p className="loading-state" role="status" aria-label="Loading activity overview">Loading activity overview<span aria-hidden="true">…</span></p> : tasks.data ? <ActivityOverview tasks={visibleTasks} /> : <p className="muted">Activity overview unavailable.</p>}
      </section>

      <section className="glass-panel" aria-labelledby="tasks-heading" aria-busy={tasksLoading}>
        <div className="section-heading">
          <div>
            <p className="eyebrow">Rolling history</p>
            <h2 id="tasks-heading">Task activity</h2>
          </div>
          <div className="section-tools">{filter}{tasks.data && <span className="item-count">{visibleTasks.length}{agentFilter ? ` of ${allTasks.length}` : ""} recent</span>}</div>
        </div>
        {tasks.error && <p className="error" role="alert">{tasks.error}</p>}
        {tasksLoading ? <p className="loading-state" role="status" aria-label="Loading task activity">Loading task activity<span aria-hidden="true">…</span></p> : tasks.data && <TaskList tasks={visibleTasks} />}
      </section>
      {showJumpToTop && <button className="jump-to-top" type="button" aria-label="Jump to top" onClick={() => window.scrollTo({ top: 0, behavior: window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })}>↑</button>}
    </main>
  );
}
