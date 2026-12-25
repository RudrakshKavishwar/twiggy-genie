"use client";

import { useState } from "react";
import { request } from "./api";

export default function GroupStart({ sessionId }: { sessionId: string | null }) {
  const [limit, setLimit] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function create() {
    const token = sessionStorage.getItem("twiggy_token");
    if (!token) return;
    setBusy(true); setError("");
    try {
      const result = await request<{ group_id: string; token: string }>("/groups", token, {
        method: "POST", body: JSON.stringify({ max_total: limit ? Number(limit) : null, session_id: sessionId })
      });
      window.location.assign(`/group?owner=${encodeURIComponent(result.group_id)}#${result.token}`);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not create group."); }
    finally { setBusy(false); }
  }
  return <details className="group-start"><summary>Order with friends</summary>
    <label>Optional group limit (₹)<input type="number" min="1" value={limit} onChange={e => setLimit(e.target.value)}/></label>
    <button type="button" className="button secondary" disabled={busy} onClick={() => void create()}>Create share link</button>
    <a href="/group">Manage groups</a>{error && <small role="alert">{error}</small>}
  </details>;
}
