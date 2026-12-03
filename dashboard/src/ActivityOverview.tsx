import { useEffect, useState } from "react";
import type { TaskActivity } from "./TaskList";

type Interval = "day" | "week" | "month";
type Period = "1d" | "7d" | "1m" | "this-month" | "custom";

function localInput(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function bucketStart(date: Date, interval: Interval): Date {
  const start = new Date(date);
  start.setHours(0, 0, 0, 0);
  if (interval === "week") start.setDate(start.getDate() - (start.getDay() + 6) % 7);
  if (interval === "month") start.setDate(1);
  return start;
}

function nextBucket(date: Date, interval: Interval): Date {
  const next = new Date(date);
  if (interval === "month") next.setMonth(next.getMonth() + 1);
  else next.setDate(next.getDate() + (interval === "week" ? 7 : 1));
  return next;
}

function periodRange(period: Exclude<Period, "custom">) {
  const end = new Date(Math.ceil(Date.now() / 60_000) * 60_000);
  const start = new Date(end);
  if (period === "1d" || period === "7d") {
    start.setTime(start.getTime() - (period === "1d" ? 1 : 7) * 24 * 3600_000);
  } else if (period === "1m") {
    const day = start.getDate();
    start.setDate(1);
    start.setMonth(start.getMonth() - 1);
    start.setDate(Math.min(day, new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate()));
  } else {
    start.setDate(1);
    start.setHours(0, 0, 0, 0);
  }
  return { start: localInput(start), end: localInput(end) };
}

export function ActivityOverview({ tasks }: { tasks: TaskActivity[] }) {
  const [range, setRange] = useState(() => periodRange("7d"));
  const [period, setPeriod] = useState<Period>("7d");
  const [interval, setInterval] = useState<Interval>("day");

  useEffect(() => {
    if (period === "custom") return;
    const timer = window.setInterval(() => setRange(periodRange(period)), 60_000);
    return () => window.clearInterval(timer);
  }, [period]);
  const { start, end } = range;
  const startTime = new Date(start).getTime();
  const endTime = new Date(end).getTime();
  const validRange = Number.isFinite(startTime) && Number.isFinite(endTime) && startTime <= endTime;
  const buckets: { start: Date; count: number }[] = [];
  if (validRange) {
    for (let date = bucketStart(new Date(startTime), interval); date.getTime() <= endTime && buckets.length <= 366; date = nextBucket(date, interval)) {
      buckets.push({ start: date, count: 0 });
    }
  }
  const tooManyBuckets = buckets.length > 366;
  const states = new Map<string, number>();
  for (const task of tasks) {
    const state = task.state.trim() || "unknown";
    states.set(state, (states.get(state) ?? 0) + 1);
    const time = task.created_at * 1000;
    if (validRange && !tooManyBuckets && time >= startTime && time <= endTime) {
      const start = bucketStart(new Date(time), interval).getTime();
      const bucket = buckets.find((item) => item.start.getTime() === start);
      if (bucket) bucket.count++;
    }
  }
  const peak = Math.max(0, ...buckets.map((bucket) => bucket.count));
  const pointPosition = (index: number, count: number) => ({
    x: buckets.length === 1 ? 50 : 2 + index * 96 / (buckets.length - 1),
    y: 92 - count / Math.max(1, peak) * 84,
  });

  return <>
    <section aria-labelledby="activity-graph-heading">
      <div className="overview-heading">
        <h3 id="activity-graph-heading">Tasks created over time</h3>
        <p>Local time</p>
      </div>
      <div className="activity-filters">
        <label>Period <select value={period} onChange={(event) => {
          const selected = event.target.value as Period;
          setPeriod(selected);
          if (selected !== "custom") setRange(periodRange(selected));
        }}>
          <option value="1d">1d</option><option value="7d">7d</option><option value="1m">1m</option><option value="this-month">This month</option><option value="custom">Custom</option>
        </select></label>
        <label>From <input type="datetime-local" value={start} onChange={(event) => { setPeriod("custom"); setRange({ ...range, start: event.target.value }); }} /></label>
        <label>To <input type="datetime-local" value={end} onChange={(event) => { setPeriod("custom"); setRange({ ...range, end: event.target.value }); }} /></label>
        <label>Group by <select value={interval} onChange={(event) => setInterval(event.target.value as Interval)}>
          <option value="day">Days</option><option value="week">Weeks</option><option value="month">Months</option>
        </select></label>
      </div>
      {!validRange ? <p className="activity-note" role="status">Choose a valid date range with the start before the end.</p> : tooManyBuckets ? <p className="activity-note" role="status">Choose a shorter range or a larger grouping (maximum 366 periods).</p> : <>
      <p className="activity-note">Peak: {peak} {peak === 1 ? "task" : "tasks"} per {interval}</p>
      <div className="activity-chart">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <polyline points={buckets.map(({ count }, index) => {
            const { x, y } = pointPosition(index, count);
            return `${x},${y}`;
          }).join(" ")} />
        </svg>
        <ol aria-label={`Tasks created by ${interval}`}>
        {buckets.map(({ start, count }, index) => {
          const time = start.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
          const { x, y } = pointPosition(index, count);
          return <li key={start.getTime()} aria-label={`${time}: ${count} ${count === 1 ? "task" : "tasks"}`} title={`${time}: ${count} ${count === 1 ? "task" : "tasks"}`} style={{ left: `${x}%`, top: `${y}%` }}>
            <span className="activity-point" />
          </li>;
        })}
        </ol>
      </div>
      <div className="activity-chart-axis" aria-hidden="true"><span>{new Date(startTime).toLocaleString()}</span><span>{new Date(endTime).toLocaleString()}</span></div>
      </>}
    </section>
    <section className="activity-summary" aria-labelledby="activity-summary-heading">
      <div className="overview-heading">
        <h3 id="activity-summary-heading">Activity by status</h3>
        <p>{tasks.length} recent {tasks.length === 1 ? "task" : "tasks"}</p>
      </div>
      {states.size ? <dl className="activity-statuses">
        {[...states.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([state, count]) =>
          <div key={state}><dt>{state.replaceAll("_", " ")}</dt><dd>{count}</dd></div>,
        )}
      </dl> : <p className="muted">No task activity yet.</p>}
      <p className="activity-note">Based on the recent task history; older tasks may not be included.</p>
    </section>
  </>;
}
