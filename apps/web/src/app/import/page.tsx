"use client";

import { ArrowRight, FileUp } from "lucide-react";
import Papa from "papaparse";
import { useState } from "react";
import { PageHeader } from "@/components/ui";
import { api } from "@/lib/api";

type RawRow = Record<string, unknown>;

export default function ImportPage() {
  const [rows, setRows] = useState<RawRow[]>([]);
  const [columns, setColumns] = useState<string[]>([]);
  const [mapping, setMapping] = useState({ input: "", output: "", feedback: "", model: "", created_at: "", metadata: "" });
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function load(file?: File) {
    if (!file) return;
    setError("");
    try {
      const text = await file.text();
      let parsed: RawRow[];
      if (file.name.toLowerCase().endsWith(".jsonl")) {
        parsed = text.split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line) as RawRow);
      } else {
        parsed = Papa.parse<RawRow>(text, { header: true, skipEmptyLines: true }).data;
      }
      if (!parsed.length) throw new Error("The file contains no records.");
      const found = Object.keys(parsed[0]);
      setRows(parsed);
      setColumns(found);
      setMapping({
        input: found.find((item) => ["input", "prompt", "question"].includes(item.toLowerCase())) ?? "",
        output: found.find((item) => ["output", "response", "answer"].includes(item.toLowerCase())) ?? "",
        feedback: found.find((item) => ["feedback", "user_feedback"].includes(item.toLowerCase())) ?? "",
        model: found.find((item) => item.toLowerCase() === "model") ?? "",
        created_at: found.find((item) => ["created_at", "timestamp"].includes(item.toLowerCase())) ?? "",
        metadata: found.find((item) => item.toLowerCase() === "metadata") ?? "",
      });
    } catch (err) { setError(err instanceof Error ? err.message : "Could not parse file"); }
  }

  async function commit() {
    if (!mapping.input || !mapping.output) return setError("Map both input and output before importing.");
    setError("");
    try {
      const payload = rows.map((row) => ({
        input: String(row[mapping.input] ?? ""),
        output: String(row[mapping.output] ?? ""),
        feedback: mapping.feedback ? String(row[mapping.feedback] ?? "") : "",
        model: mapping.model ? String(row[mapping.model] ?? "unknown") : "unknown",
        created_at: mapping.created_at ? row[mapping.created_at] : null,
        metadata: mapping.metadata && typeof row[mapping.metadata] === "object" ? row[mapping.metadata] : {},
      }));
      const result = await api<{ imported: number }>("/imports", { method: "POST", body: JSON.stringify({ rows: payload }) });
      setMessage(`${result.imported} traces imported. Their corrections are now pending review.`);
      setRows([]);
    } catch (err) { setError(err instanceof Error ? err.message : "Import failed"); }
  }

  return <>
    <PageHeader eyebrow="01 / Ingest" title="Bring the failures, not the firehose." description="Import only outputs worth reviewing. LoopForge is deliberately not an observability product." />
    {error && <p className="error">{error}</p>}{message && <p className="success">{message}</p>}
    {!rows.length ? <section className="dropzone reveal">
      <label><FileUp size={35} /><strong>Choose a CSV or flat JSONL file</strong><span>Required later: input + output. Feedback, model, timestamp, and metadata are optional.</span><input type="file" accept=".csv,.jsonl" onChange={(event) => load(event.target.files?.[0])} /></label>
    </section> : <div className="stack reveal">
      <section className="panel">
        <div className="panel-header"><div><span className="step">1</span><h2>Map columns</h2><p>{rows.length} records detected. Input and output are required.</p></div><button className="btn" onClick={() => setRows([])}>Choose another file</button></div>
        <div className="form-grid">{Object.keys(mapping).map((field) => <label key={field}>{field.replace("_", " ")}<select value={mapping[field as keyof typeof mapping]} onChange={(event) => setMapping({...mapping, [field]: event.target.value})}><option value="">Not mapped</option>{columns.map((column) => <option key={column}>{column}</option>)}</select></label>)}</div>
      </section>
      <section className="panel">
        <div className="panel-header"><div><span className="step">2</span><h2>Preview</h2><p>Inspect the first five records before committing them.</p></div><button className="btn btn-primary" onClick={commit}>Import {rows.length} traces <ArrowRight size={14} /></button></div>
        <div className="table-wrap"><table><thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{rows.slice(0,5).map((row, index) => <tr key={index}>{columns.map((column) => <td className="truncate" key={column}>{typeof row[column] === "object" ? JSON.stringify(row[column]) : String(row[column] ?? "")}</td>)}</tr>)}</tbody></table></div>
      </section>
    </div>}
  </>;
}
