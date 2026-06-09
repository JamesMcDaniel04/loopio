"use client";

import { ArrowRight, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Empty, PageHeader, Status, formatDate } from "@/components/ui";
import { api } from "@/lib/api";
import type { Job } from "@/lib/types";

export default function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
  const load = () => api<Job[]>("/jobs").then(setJobs).catch((err) => setError(err.message));
  useEffect(() => { load(); const timer = setInterval(load, 10000); return () => clearInterval(timer); }, []);
  return <>
    <PageHeader eyebrow="04 / Candidates" title="Training state that survives the browser." description="Provider jobs are submitted and polled by workers. Candidate model IDs appear here when the provider finishes." actions={<button className="btn" onClick={load}><RefreshCw size={14}/> Refresh status</button>} />
    {error && <p className="error">{error}</p>}
    <section className="panel reveal">
      {jobs.length ? <div className="table-wrap"><table><thead><tr><th>Candidate</th><th>Dataset</th><th>Provider</th><th>Status</th><th>Created</th><th /></tr></thead><tbody>{jobs.map((job) => <tr key={job.id}><td><strong className="mono">{job.candidate_model_id ?? job.provider_job_id ?? job.id.slice(0,8)}</strong>{job.sanitized_error && <p className="error">{job.sanitized_error}</p>}</td><td>v{job.dataset_version}</td><td style={{textTransform:"capitalize"}}>{job.provider}</td><td><Status value={job.status} simulated={job.simulated}/></td><td>{formatDate(job.created_at)}</td><td><Link className="btn btn-small" href={`/jobs/${job.id}`}>Report <ArrowRight size={12}/></Link></td></tr>)}</tbody></table></div> : <Empty>No candidates yet. Compile a dataset and trigger training.</Empty>}
    </section>
  </>;
}
