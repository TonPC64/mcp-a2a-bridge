import { useState } from "react";
import { DetailDialog } from "./DetailDialog";
import type { TaskActivity } from "./TaskList";

export interface AgentSkill {
  id: string;
  name: string;
  description: string;
  tags: string[];
  examples: string[];
}

export interface Agent {
  name: string;
  configured_url: string;
  reachable: boolean;
  enabled?: boolean;
  provider?: string;
  description?: string;
  version?: string;
  url?: string | null;
  streaming?: boolean;
  input_modes?: string[];
  output_modes?: string[];
  skills?: AgentSkill[];
  error?: string;
  instructions?: { path: string; text?: string; truncated?: boolean; error?: string };
}

const PROVIDER_PATTERNS: Array<[RegExp, string]> = [
  [/\bclaude\b|^claude[_-]/i, "Claude"],
  [/\bcodex\b|^codex[_-]/i, "Codex"],
  [/\bcopilot\b|^copilot[_-]/i, "Copilot"],
  [/^(agy|antigravity)([_-]|$)/i, "Antigravity"],
  [/\bgemini\b|^gemini[_-]/i, "Gemini"],
  [/\bhermes\b|^hermes[_-]/i, "Hermes"],
  [/^llm[_-]?council([_-]|$)/i, "LLM Council"],
];

export function resolveProvider(agent: Agent): string {
  const explicit = agent.provider?.trim();
  if (explicit) return explicit;
  for (const [pattern, label] of PROVIDER_PATTERNS) {
    if (pattern.test(agent.name)) return label;
  }
  return "Other";
}

function groupAgentsByProvider(agents: Agent[]): Array<{ provider: string; agents: Agent[] }> {
  const grouped = new Map<string, Agent[]>();
  for (const agent of agents) {
    const provider = resolveProvider(agent);
    const list = grouped.get(provider);
    if (list) list.push(agent);
    else grouped.set(provider, [agent]);
  }
  return [...grouped.entries()]
    .map(([provider, items]) => ({ provider, agents: items }))
    .sort((a, b) => b.agents.length - a.agents.length || a.provider.localeCompare(b.provider));
}

export function AgentList({ agents, tasks = [], onToggle }: { agents: Agent[]; tasks?: TaskActivity[]; onToggle?: (name: string, enabled: boolean) => void }) {
  if (agents.length === 0) {
    return <p className="empty-state" role="status">No agents configured yet.</p>;
  }

  const groups = groupAgentsByProvider(agents);
  const toggleHandler = onToggle ?? setEnabled;

  return (
    <div className="agent-groups">
      {groups.map(({ provider, agents: groupAgents }) => {
        const headingId = `agent-group-${provider.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
        return (
          <section className="agent-group" aria-labelledby={headingId} key={provider}>
            <div className="agent-group-header">
              <h3 className="agent-group-title" id={headingId}>{provider}</h3>
              <span className="agent-group-count">{groupAgents.length}</span>
            </div>
            <div className="agent-grid agent-grid-compact">
              {groupAgents.map((agent) => (
                <AgentCard
                  agent={agent}
                  onToggle={toggleHandler}
                  key={agent.name}
                  taskCount={tasks.filter((task) => (task.destination ?? task.source ?? task.agent) === agent.name).length}
                />
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}

async function setEnabled(name: string, enabled: boolean) {
  await fetch(`/api/agents/${encodeURIComponent(name)}/enabled`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }) });
}

function AgentCard({ agent, taskCount, onToggle }: { agent: Agent; taskCount: number; onToggle: (name: string, enabled: boolean) => void }) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const skills = agent.skills ?? [];
  const active = agent.enabled !== false;
  const headingId = `agent-${agent.name.replace(/[^a-zA-Z0-9_-]/g, "-")}`;

  return (
    <article className={`agent-card${active ? (agent.reachable ? "" : " agent-card-unreachable") : " agent-card-inactive"}`} aria-labelledby={headingId} tabIndex={0} onClick={() => setDetailsOpen(true)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setDetailsOpen(true); } }}>
      <header className="agent-card-header">
        <h3 id={headingId}>{agent.name}</h3>
        <button type="button" role="switch" aria-checked={active} aria-label={`${agent.name} active`} title={active ? "Active, click to deactivate" : "Inactive, click to activate"} className={`ios-toggle${active ? " ios-toggle-on" : ""}`} onClick={(event) => { event.stopPropagation(); onToggle(agent.name, !active); }} onKeyDown={(event) => event.stopPropagation()}><span className="ios-toggle-knob" /></button>
        <span className={`agent-status-dot agent-status-${!active ? "inactive" : agent.reachable ? "reachable" : "unreachable"}`} role="status" aria-live="polite" aria-label={`${agent.name} is ${agent.reachable ? "reachable" : "unreachable"}`} title={`${agent.name} is ${agent.reachable ? "reachable" : "unreachable"}`} />
      </header>

      <p className="agent-task-count">{taskCount} {taskCount === 1 ? "task" : "tasks"}{!active && <span className="agent-inactive-tag">Inactive</span>}</p>
      {detailsOpen && <DetailDialog title={`${agent.name} details`} closeLabel={`Close ${agent.name} details`} onClose={() => setDetailsOpen(false)}>
        <p>Status <span className={`badge ${!active ? "" : agent.reachable ? "badge-ok" : "badge-error"}`}>{!active ? "inactive" : agent.reachable ? "reachable" : "unreachable"}</span></p>
        {agent.description && <p className="agent-description">{agent.description}</p>}
        {agent.configured_url && <dl className="agent-metadata"><div><dt>Address</dt><dd><code>{agent.configured_url}</code></dd></div></dl>}
        {!agent.reachable && agent.error && <p className="agent-error" role="alert">Connection issue: {agent.error}</p>}
        {skills.length > 0 && <section className="agent-skills" aria-label={`${agent.name} skills`}><h4>Skills</h4><div className="skill-list">{skills.map((skill) => <span className="skill-chip" key={skill.id}>{skill.name}</span>)}</div></section>}
        {agent.instructions && <section className="agent-instructions" aria-label={`${agent.name} instructions`}><h4>Prompt / AGENTS.md</h4><p><code>{agent.instructions.path}</code></p>{agent.instructions.error ? <p className="agent-error" role="alert">Cannot read: {agent.instructions.error}</p> : <pre className="agent-instructions-text">{agent.instructions.text}{agent.instructions.truncated ? "\n… (truncated)" : ""}</pre>}</section>}
      </DetailDialog>}
    </article>
  );
}
