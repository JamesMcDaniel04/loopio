"use client";

import { ArrowRight, Boxes, Braces, FlaskConical, Inbox } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Dashboard } from "@/lib/types";
import { Empty, PageHeader, Status, formatDate } from "@/components/ui";

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    api<Dashboard>("/dashboard").then(setData).catch((err) => setError(err.message));
  }, []);
  const stats = [
    ["Imported traces", data?.traces ?? 0],
    ["Pending review", data?.pending ?? 0],
    ["Approved", data?.approved ?? 0],
    ["Dataset versions", data?.datasets ?? 0],
    ["Candidate jobs", data?.jobs ?? 0],
  ];
  async function seedDemo() {
    setError("");
    try {
      await api("/demo/seed", { method: "POST" });
      setMessage("Demo workspace seeded with 40 approved corrections and a complete mock report.");
      setData(await api<Dashboard>("/dashboard"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo seed failed");
    }
  }
  return (
    <>
      <PageHeader
        eyebrow="Control room / single workspace"
        title="Turn corrections into a candidate worth testing."
        description="LoopForge owns the workflow after feedback is confirmed: review the failure, compile the approved answer, train a candidate, and inspect the evidence."
        actions={<><button className="btn" onClick={seedDemo}>Load demo workspace</button><Link className="btn btn-primary" href="/import"><Inbox size={15} /> Import traces</Link></>}
      />
      {error && <p className="error">{error}</p>}
      {message && <p className="success">{message}</p>}
      <section className="stats reveal">
        {stats.map(([label, value]) => <div className="stat" key={label}><span>{label}</span><strong>{value}</strong></div>)}
      </section>
      <section className="grid-2 reveal">
        <div className="panel">
          <div className="panel-header"><div><h2>The working loop</h2><p>Each stage produces durable lineage for the next.</p></div></div>
          <div className="stack">
            {[
              ["/import", Inbox, "01 / Import", "Bring bad outputs and their raw feedback."],
              ["/review", Braces, "02 / Review", "Approve as-is or write the ideal answer."],
              ["/datasets", Boxes, "03 / Compile", "Create a versioned train and holdout split."],
              ["/jobs", FlaskConical, "04 / Train + evaluate", "Run a candidate and inspect its gate."],
            ].map(([href, Icon, title, description]) => {
              const ItemIcon = Icon as typeof Inbox;
              return <Link className="panel row-link" href={href as string} key={href as string} style={{display:"flex",alignItems:"center",gap:14,padding:14,boxShadow:"none"}}>
                <ItemIcon size={19} /><div style={{flex:1}}><strong>{title as string}</strong><small style={{display:"block",color:"var(--muted)",marginTop:3}}>{description as string}</small></div><ArrowRight size={16} />
              </Link>;
            })}
          </div>
        </div>
        <div className="panel">
          <div className="panel-header"><div><h2>Latest candidate</h2><p>State is persisted outside the browser.</p></div></div>
          {data?.latest_job ? <div className="stack">
            <Status value={data.latest_job.status} simulated={data.latest_job.simulated} />
            <div className="candidate-id">{data.latest_job.candidate_model_id ?? data.latest_job.provider_job_id ?? "Waiting for provider job ID"}</div>
            <div className="metric-row">
              <div className="metric"><span>Dataset</span><strong>v{data.latest_job.dataset_version}</strong></div>
              <div className="metric"><span>Provider</span><strong style={{fontSize:18,textTransform:"capitalize"}}>{data.latest_job.provider}</strong></div>
              <div className="metric"><span>Updated</span><strong style={{fontSize:13}}>{formatDate(data.latest_job.updated_at)}</strong></div>
            </div>
            <Link className="btn btn-dark" href={`/jobs/${data.latest_job.id}`}>Open candidate report <ArrowRight size={14} /></Link>
          </div> : <Empty>No training jobs yet. Compile a dataset to start.</Empty>}
        </div>
      </section>
    </>
  );
}
