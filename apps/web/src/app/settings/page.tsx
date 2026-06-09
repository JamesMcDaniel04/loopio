"use client";

import { KeyRound, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Empty, Notice, PageHeader, formatDate } from "@/components/ui";
import { api } from "@/lib/api";
import type { Credential } from "@/lib/types";

export default function SettingsPage() {
  const [credentials, setCredentials] = useState<Credential[]>([]);
  const [provider, setProvider] = useState("together");
  const [key, setKey] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const load = () => api<Credential[]>("/credentials").then(setCredentials).catch((err) => setError(err.message));
  useEffect(() => {
    void load();
  }, []);
  async function save() {
    try { await api(`/credentials/${provider}`, { method:"PUT", body: JSON.stringify({provider, api_key:key}) }); setKey(""); setMessage(`${provider} credential encrypted and stored.`); load(); }
    catch (err) { setError(err instanceof Error ? err.message : "Save failed"); }
  }
  async function remove(name: string) {
    if (!window.confirm(`Delete the stored ${name} credential?`)) return;
    try { await api(`/credentials/${name}`, {method:"DELETE"}); setMessage(`${name} credential deleted.`); load(); }
    catch (err) { setError(err instanceof Error ? err.message : "Delete failed"); }
  }
  return <>
    <PageHeader eyebrow="Workspace security" title="Bring your own provider access." description="Raw keys are never returned by the API. Stored credentials are encrypted with AES-256-GCM under the workspace master key." />
    {error && <p className="error">{error}</p>}{message && <p className="success">{message}</p>}
    <section className="grid-2 reveal">
      <div className="panel"><div className="panel-header"><div><h2>Configure provider</h2><p>Keys are validated before encrypted storage. Saving again replaces the existing credential.</p></div><KeyRound size={20}/></div>
        <div className="stack"><label>Provider<select value={provider} onChange={(event) => setProvider(event.target.value)}><option value="together">Together AI · training + inference</option><option value="openai">OpenAI · embeddings only</option></select></label><label>API key<input type="password" value={key} onChange={(event) => setKey(event.target.value)} placeholder="Key is encrypted before persistence" /></label><button className="btn btn-primary" disabled={key.length < 8} onClick={save}>Encrypt and store key</button><Notice>Set a strong, random CREDENTIAL_MASTER_KEY before using real credentials. The development default is not acceptable outside local use.</Notice></div>
      </div>
      <div className="panel"><div className="panel-header"><div><h2>Stored credentials</h2><p>Metadata only. Raw values never leave the API.</p></div></div>
        {credentials.length ? <div className="stack">{credentials.map((item) => <div className="panel" key={item.provider} style={{boxShadow:"none",padding:15}}><div style={{display:"flex",justifyContent:"space-between",gap:12,alignItems:"center"}}><div><strong style={{textTransform:"capitalize"}}>{item.provider}</strong><small style={{display:"block",color:"var(--muted)",marginTop:4}}>Last used: {formatDate(item.last_used_at)}</small></div><button className="btn btn-danger btn-small" onClick={() => remove(item.provider)}><Trash2 size={12}/> Delete</button></div></div>)}</div> : <Empty>No provider credentials configured. The mock provider remains available.</Empty>}
      </div>
    </section>
  </>;
}
