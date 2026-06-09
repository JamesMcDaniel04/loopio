"use client";

import { Download, Eye, Hammer, Play } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Empty, Notice, PageHeader, Status, confirmPii, formatDate } from "@/components/ui";
import { api, downloadDataset } from "@/lib/api";
import type { Dataset, Job } from "@/lib/types";

export default function DatasetsPage() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selected, setSelected] = useState<Dataset | null>(null);
  const [provider, setProvider] = useState("mock");
  const [baseModel, setBaseModel] = useState("Qwen/Qwen3.5-4B");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const load = () => api<Dataset[]>("/datasets").then(setDatasets).catch((err) => setError(err.message));
  useEffect(() => {
    void load();
  }, []);
  async function compile() {
    setError("");
    try { const data = await api<Dataset>("/datasets", { method: "POST" }); setSelected(data); setMessage(`Dataset v${data.version} compiled.`); load(); }
    catch (err) { setError(err instanceof Error ? err.message : "Compile failed"); }
  }
  async function inspect(id: string) {
    try { setSelected(await api<Dataset>(`/datasets/${id}`)); } catch (err) { setError(err instanceof Error ? err.message : "Load failed"); }
  }
  async function exportFile(id: string) {
    if (!confirmPii("exporting this dataset")) return;
    try { await downloadDataset(id); } catch (err) { setError(err instanceof Error ? err.message : "Export failed"); }
  }
  async function train() {
    if (!selected || !confirmPii("triggering training")) return;
    try {
      const job = await api<Job>("/jobs", { method: "POST", body: JSON.stringify({ dataset_id: selected.id, provider, base_model: baseModel, pii_acknowledged: true }) });
      setMessage(`Candidate job ${job.id.slice(0,8)} queued.`);
    } catch (err) { setError(err instanceof Error ? err.message : "Training failed"); }
  }
  return <>
    <PageHeader eyebrow="03 / Compile" title="Version every approved decision." description="Compilation freezes the current approved corrections into a reproducible 80/20 training and holdout split." actions={<button className="btn btn-primary" onClick={compile}><Hammer size={15}/> Compile approved corrections</button>} />
    {error && <p className="error">{error}</p>}{message && <p className="success">{message}</p>}
    <Notice>You are responsible for ensuring exported and trained data contains no PII. LoopForge does not scan for it.</Notice>
    <section className="grid-2 reveal" style={{marginTop:18}}>
      <div className="panel">
        <div className="panel-header"><div><h2>Dataset lineage</h2><p>Every compile creates a new immutable version.</p></div></div>
        {datasets.length ? <div className="table-wrap"><table><thead><tr><th>Version</th><th>Split</th><th>Status</th><th>Created</th><th /></tr></thead><tbody>{datasets.map((dataset) => <tr key={dataset.id}><td><strong>v{dataset.version}</strong><br/><span className="mono">{dataset.example_count} total</span></td><td>{dataset.training_count} train / {dataset.eval_count} eval</td><td><Status value={dataset.status}/></td><td>{formatDate(dataset.created_at)}</td><td><button className="btn btn-small" onClick={() => inspect(dataset.id)}><Eye size={12}/> Inspect</button></td></tr>)}</tbody></table></div> : <Empty>Approve corrections, then compile the first dataset.</Empty>}
      </div>
      <div className="panel">
        <div className="panel-header"><div><h2>{selected ? `Dataset v${selected.version}` : "Dataset inspector"}</h2><p>Training requires at least 10 examples after holdout.</p></div></div>
        {selected ? <div className="stack">
          <div className="metric-row"><div className="metric"><span>Total</span><strong>{selected.example_count}</strong></div><div className="metric"><span>Train</span><strong>{selected.training_count}</strong></div><div className="metric"><span>Holdout</span><strong>{selected.eval_count}</strong></div></div>
          {selected.examples && <div className="table-wrap" style={{maxHeight:260}}><table><thead><tr><th>Split</th><th>Input</th><th>Reference</th></tr></thead><tbody>{selected.examples.map((item) => <tr key={item.id}><td><Status value={item.split === "train" ? "approved" : "needs_review"}/></td><td>{item.messages[0].content}</td><td>{item.messages[1].content}</td></tr>)}</tbody></table></div>}
          <div className="form-grid" style={{gridTemplateColumns:"1fr 2fr"}}><label>Provider<select value={provider} onChange={(event) => setProvider(event.target.value)}><option value="mock">Mock · simulated</option><option value="together">Together AI</option></select></label><label>Base model<input value={baseModel} onChange={(event) => setBaseModel(event.target.value)} /></label></div>
          <div className="review-actions"><button className="btn" onClick={() => exportFile(selected.id)}><Download size={13}/> Export JSONL</button><button className="btn btn-primary" onClick={train} disabled={selected.training_count < 10}><Play size={13}/> Train candidate</button><Link className="btn" href="/jobs">View jobs</Link></div>
        </div> : <Empty>Select a dataset version to inspect its exact examples and launch training.</Empty>}
      </div>
    </section>
  </>;
}
