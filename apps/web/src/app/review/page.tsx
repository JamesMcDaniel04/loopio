"use client";

import { Check, CheckCheck, RotateCcw, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Empty, PageHeader, Status } from "@/components/ui";
import { api } from "@/lib/api";
import type { Correction } from "@/lib/types";

const tags = ["wrong_facts", "bad_tone", "hallucination", "missing_step", "formatting", "refusal", "incomplete"];

function ReviewCard({ item, refresh }: { item: Correction; refresh: () => void }) {
  const [output, setOutput] = useState(item.corrected_output ?? "");
  const [selected, setSelected] = useState(item.tags);
  const [error, setError] = useState("");
  async function update(action: string, correctedOutput?: string) {
    try {
      await api(`/corrections/${item.id}`, { method: "PATCH", body: JSON.stringify({ action, corrected_output: correctedOutput, tags: selected }) });
      refresh();
    } catch (err) { setError(err instanceof Error ? err.message : "Update failed"); }
  }
  return <article className="review-card reveal">
    <div className="review-context"><Status value={item.status} /><h3>{item.input}</h3><div className="output">{item.output}</div>{item.feedback && <p className="feedback">Feedback: {item.feedback}</p>}<p className="mono" style={{color:"var(--muted)"}}>{item.model}</p></div>
    <div className="review-editor"><label>Ideal answer<textarea value={output} onChange={(event) => setOutput(event.target.value)} placeholder="Write the answer this model should have produced..." /></label>
      <div className="tag-list" style={{marginTop:10}}>{tags.map((tag) => <button className={selected.includes(tag) ? "filter active" : "filter"} key={tag} onClick={() => setSelected(selected.includes(tag) ? selected.filter((item) => item !== tag) : [...selected, tag])}>{tag.replace("_"," ")}</button>)}</div>
      {error && <p className="error">{error}</p>}
      <div className="review-actions"><button className="btn btn-primary btn-small" onClick={() => update("approve", output)}><Check size={13}/> Approve correction</button><button className="btn btn-small" onClick={() => update("approve_as_is")}><CheckCheck size={13}/> Approve as-is</button><button className="btn btn-danger btn-small" onClick={() => update("reject")}><X size={13}/> Reject</button>{item.status !== "pending" && <button className="btn btn-small" onClick={() => update("pending", output)}><RotateCcw size={13}/> Reopen</button>}</div>
    </div>
  </article>;
}

export default function ReviewPage() {
  const [items, setItems] = useState<Correction[]>([]);
  const [filter, setFilter] = useState("pending");
  const [error, setError] = useState("");
  const load = () => api<Correction[]>(`/corrections?status=${filter}`).then(setItems).catch((err) => setError(err.message));
  useEffect(() => {
    void api<Correction[]>(`/corrections?status=${filter}`)
      .then(setItems)
      .catch((err) => setError(err.message));
  }, [filter]);
  return <>
    <PageHeader eyebrow="02 / Label" title="The correction editor is the product." description="Turn raw negative signals into approved answers. Every approved answer becomes durable training lineage." />
    <div className="panel-header"><div className="filters">{["all","pending","approved","rejected"].map((item) => <button className={filter === item ? "filter active" : "filter"} onClick={() => setFilter(item)} key={item}>{item}</button>)}</div><span className="mono">{items.length} shown</span></div>
    {error && <p className="error">{error}</p>}
    <section className="stack">{items.map((item) => <ReviewCard item={item} refresh={load} key={item.id} />)}{!items.length && <Empty>No corrections match this filter.</Empty>}</section>
  </>;
}
