"use client";

import { FlaskConical, RefreshCw, RotateCcw } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Empty, Notice, PageHeader, Status, confirmPii, formatDate } from "@/components/ui";
import { api } from "@/lib/api";
import type { Dataset, EvalRun, Job } from "@/lib/types";

type Report = { job: Job; dataset: Dataset; eval: EvalRun | null };

export default function CandidatePage() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<Report | null>(null);
  const [evalRun, setEvalRun] = useState<EvalRun | null>(null);
  const [baseline, setBaseline] = useState("mock-baseline");
  const [thresholds, setThresholds] = useState({
    improve_delta: 0.05,
    regress_delta: -0.05,
    promote_threshold: 0.65,
    regress_threshold: 0.1,
    min_examples: 20,
  });
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const load = () => api<Report>(`/jobs/${id}/report`).then((data) => { setReport(data); if (data.eval) setEvalRun(data.eval); }).catch((err) => setError(err.message));
  useEffect(() => {
    const refresh = () => api<Report>(`/jobs/${id}/report`).then((data) => {
      setReport(data);
      if (data.eval) setEvalRun(data.eval);
    }).catch((err) => setError(err.message));
    void refresh();
    const timer = setInterval(refresh, 10000);
    return () => clearInterval(timer);
  }, [id]);
  async function evaluate() {
    if (!confirmPii("running this evaluation")) return;
    try { setEvalRun(await api<EvalRun>(`/jobs/${id}/evals`, { method:"POST", body: JSON.stringify({ baseline_model: baseline, pii_acknowledged: true, ...thresholds }) })); setMessage("Evaluation completed."); }
    catch (err) { setError(err instanceof Error ? err.message : "Evaluation failed"); }
  }
  async function retry() {
    try { const job = await api<Job>(`/jobs/${id}/retry`, { method:"POST" }); setMessage(`Retry ${job.id.slice(0,8)} queued.`); }
    catch (err) { setError(err instanceof Error ? err.message : "Retry failed"); }
  }
  const run = evalRun;
  return <>
    <PageHeader eyebrow="Candidate model report" title={report?.job.candidate_model_id ?? "Candidate in progress"} description="The gate is evidence for further testing, never an automatic deployment decision." actions={<button className="btn" onClick={load}><RefreshCw size={14}/> Refresh</button>} />
    {error && <p className="error">{error}</p>}{message && <p className="success">{message}</p>}
    {!report ? <Empty>Loading candidate state…</Empty> : <div className="stack reveal">
      <section className="grid-2">
        <div className="panel"><div className="panel-header"><div><h2>Training summary</h2><p>Submitted {formatDate(report.job.created_at)}</p></div><Status value={report.job.status} simulated={report.job.simulated}/></div>
          <div className="candidate-id">{report.job.candidate_model_id ?? report.job.provider_job_id ?? "Waiting for provider submission"}</div>
          <div className="metric-row" style={{marginTop:12}}><div className="metric"><span>Dataset</span><strong>v{report.dataset.version}</strong></div><div className="metric"><span>Train</span><strong>{report.dataset.training_count}</strong></div><div className="metric"><span>Holdout</span><strong>{report.dataset.eval_count}</strong></div></div>
          {report.job.status === "failed" && <div className="stack" style={{marginTop:12}}><p className="error">{report.job.sanitized_error}</p><button className="btn btn-danger" onClick={retry}><RotateCcw size={13}/> Retry failed job</button></div>}
        </div>
        <div className="panel"><div className="panel-header"><div><h2>Run eval gate</h2><p>Compare baseline and candidate to held-out references.</p></div><FlaskConical size={20}/></div>
          <Notice>Similarity-based scoring, not human judgment. Treat it as a filter, not a verdict.</Notice>
          <label style={{marginTop:14}}>Baseline model<input value={baseline} onChange={(event) => setBaseline(event.target.value)}/></label>
          <div className="form-grid" style={{marginTop:10}}>
            <label>Improve delta<input type="number" step="0.01" value={thresholds.improve_delta} onChange={(event) => setThresholds({...thresholds, improve_delta:Number(event.target.value)})}/></label>
            <label>Regression delta<input type="number" step="0.01" value={thresholds.regress_delta} onChange={(event) => setThresholds({...thresholds, regress_delta:Number(event.target.value)})}/></label>
            <label>Min examples<input type="number" min="1" value={thresholds.min_examples} onChange={(event) => setThresholds({...thresholds, min_examples:Number(event.target.value)})}/></label>
            <label>Improved floor<input type="number" min="0" max="1" step="0.05" value={thresholds.promote_threshold} onChange={(event) => setThresholds({...thresholds, promote_threshold:Number(event.target.value)})}/></label>
            <label>Regression ceiling<input type="number" min="0" max="1" step="0.01" value={thresholds.regress_threshold} onChange={(event) => setThresholds({...thresholds, regress_threshold:Number(event.target.value)})}/></label>
          </div>
          <button className="btn btn-primary" style={{marginTop:10}} onClick={evaluate} disabled={report.job.status !== "complete"}>Run similarity eval</button>
        </div>
      </section>
      {run ? <section className="panel">
        <div className="panel-header"><div><h2>Evaluation gate</h2><p>{run.eval_count} held-out examples · {run.simulated ? "mocked inference or embeddings" : "provider-backed"}</p></div><Status value={run.recommendation}/></div>
        <div className="metric-row"><div className="metric"><span>Likely improved</span><strong>{run.likely_improved}</strong></div><div className="metric"><span>Needs review</span><strong>{run.needs_review}</strong></div><div className="metric"><span>Likely regression</span><strong>{run.likely_regression}</strong></div></div>
        <div className="bucket-bar" style={{margin:"15px 0"}}>{["likely_improved","needs_review","likely_regression"].map((bucket) => { const count = bucket === "likely_improved" ? run.likely_improved : bucket === "needs_review" ? run.needs_review : run.likely_regression; return <span key={bucket} style={{width:`${run.eval_count ? count/run.eval_count*100 : 0}%`}}/>; })}</div>
        <div className="recommendation"><h3>{run.recommendation.replaceAll("_"," ")}</h3><p>{run.recommendation_reason}</p></div>
        {run.results && <div className="table-wrap" style={{marginTop:16}}><table><thead><tr><th>Input</th><th>Baseline</th><th>Candidate</th><th>Delta</th><th>Bucket</th></tr></thead><tbody>{run.results.map((item) => <tr key={item.id}><td>{item.input}</td><td>{item.baseline_output}</td><td>{item.candidate_output}</td><td className="mono">{item.delta.toFixed(3)}</td><td><Status value={item.bucket}/></td></tr>)}</tbody></table></div>}
      </section> : <Empty>No evaluation has been run for this candidate.</Empty>}
    </div>}
  </>;
}
