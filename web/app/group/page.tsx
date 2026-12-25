"use client";

import { useEffect, useState } from "react";
import { request } from "../../components/api";

type Item = { item_id: string; dish_id: string; name: string; price: number; quantity: number; added_by: string;
  own: boolean; blocked_reason: string | null };
type Group = { restaurant_name: string; items: Item[]; menu: { id: string; name: string; price: number;
  blocked_reason: string | null }[]; total: number; max_total: number | null; merged: boolean;
  your_preferences: { name: string; diet: string; allergens: string[] } | null };
const allergies = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];

export default function GroupPage() {
  const [owner, setOwner] = useState("");
  const [groupId, setGroupId] = useState("");
  const [share, setShare] = useState("");
  const [participant, setParticipant] = useState("");
  const [data, setData] = useState<Group | null>(null);
  const [groups, setGroups] = useState<{ group_id: string; revoked: boolean }[]>([]);
  const [name, setName] = useState("");
  const [diet, setDiet] = useState("veg");
  const [selected, setSelected] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("owner") || "";
    const link = window.location.hash.slice(1);
    setOwner(sessionStorage.getItem("twiggy_token") || "");
    setGroupId(id); setShare(link);
    setParticipant(link && !id ? sessionStorage.getItem("twiggy_guest_" + link) || "" : "");
    setReady(true);
  }, []);
  const guestHeaders = () => ({ "X-Group-Token": share, "X-Group-Participant": participant });
  useEffect(() => {
    if (!ready || (!groupId && !participant)) return;
    let active = true;
    async function refresh() {
      try {
        const value = groupId ? await request<Group>(`/groups/${groupId}/owner`, owner)
          : await request<Group>("/groups/guest/view", undefined, { headers: guestHeaders() });
        if (active) setData(value);
      } catch (e) { if (active) setError(e instanceof Error ? e.message : "Group unavailable."); }
    }
    void refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => { active = false; window.clearInterval(timer); };
  // The headers are derived from these values.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, groupId, participant, share, owner]);
  useEffect(() => {
    if (ready && !groupId && !share && owner) {
      request<{ group_id: string; revoked: boolean }[]>("/groups", owner).then(setGroups).catch(() => {});
    }
  }, [ready, groupId, share, owner]);
  async function action(work: () => Promise<void>) {
    setBusy(true); setError("");
    try { await work(); } catch (e) { setError(e instanceof Error ? e.message : "Request failed."); }
    finally { setBusy(false); }
  }
  async function saveProfile() {
    const body = JSON.stringify({ name, diet, allergens: selected });
    if (participant) {
      await request("/groups/guest/profile", undefined, { method: "PUT", headers: guestHeaders(), body });
      setEditing(false);
    } else {
      const result = await request<{ participant_token: string }>("/groups/guest/join", undefined,
        { method: "POST", headers: guestHeaders(), body });
      sessionStorage.setItem("twiggy_guest_" + share, result.participant_token);
      setParticipant(result.participant_token);
    }
  }
  async function quantity(dish_id: string, quantity: number) {
    await request("/groups/guest/items", undefined, { method: "PUT", headers: guestHeaders(),
      body: JSON.stringify({ dish_id, quantity }) });
    setData(await request<Group>("/groups/guest/view", undefined, { headers: guestHeaders() }));
  }
  async function ownerAction(path: string) {
    await request(`/groups/${groupId}/${path}`, owner, { method: "POST" });
    setData(await request<Group>(`/groups/${groupId}/owner`, owner));
  }
  return <main className="content narrow group-page">
    <a className="back-link" href="/">← Back to Twiggy Genie</a>
    <div className="page-intro"><p className="section-eyebrow">SHARED TABLE</p><h2>Group cart</h2>
      <p>Everyone can add safe picks. Only the host can review and place the order.</p></div>
    {error && <p role="alert" className="warning">{error}</p>}
    {ready && !groupId && !share && <section className="profile-surface"><h3>Your groups</h3>
      {owner ? groups.map(g => <p key={g.group_id}><a href={`/group?owner=${g.group_id}`}>Open group {g.group_id.slice(0, 8)} {g.revoked ? "(link revoked)" : ""}</a></p>)
        : <p>Sign in on the home page to manage groups.</p>}</section>}
    {ready && share && !groupId && (!participant || editing) && <form className="profile-surface" onSubmit={e => {
      e.preventDefault(); void action(saveProfile);
    }}><h3>{participant ? "Update your preferences" : "Join this table"}</h3>
      <label className="field-label">Display name<input required maxLength={60} value={name} onChange={e => setName(e.target.value)}/></label>
      <label className="field-label">Your diet<select value={diet} onChange={e => setDiet(e.target.value)}>
        {["veg", "jain", "eggetarian", "nonveg"].map(d => <option key={d}>{d}</option>)}</select></label>
      <p>Allergens to avoid</p><div className="prompt-row">{allergies.map(a => <button type="button" key={a}
        aria-pressed={selected.includes(a)} onClick={() => setSelected(prev => prev.includes(a) ? prev.filter(x => x !== a) : [...prev, a])}>{a}</button>)}</div>
      <button className="button orange" disabled={busy}>Save preferences</button>
    </form>}
    {data && (groupId || (participant && !editing)) && <section className="profile-surface">
      <h3>{data.restaurant_name}</h3>
      {groupId && share && <label className="field-label">Share link<input readOnly value={`${typeof window !== "undefined" ? window.location.origin : ""}/group#${share}`}
        onFocus={e => e.target.select()}/></label>}
      <h3>Items by person</h3>
      {data.items.map(item => <div className="cart-line" key={item.item_id}>
        <div><b>{item.quantity} × {item.name}</b><small>{item.added_by} · ₹{item.price * item.quantity}</small>
          {item.blocked_reason && <small role="alert">Unavailable for this group · {item.blocked_reason}</small>}</div>
        {groupId ? <button disabled={busy} onClick={() => void action(() => ownerAction(`remove/${item.dish_id}`))}>Remove dish</button>
          : item.own && <button disabled={busy} onClick={() => void action(() => quantity(item.dish_id, 0))}>Remove mine</button>}
      </div>)}
      <p><b>Total ₹{data.total}</b>{data.max_total ? ` · Limit ₹${data.max_total}` : ""}</p>
      {groupId ? <div className="prompt-row">
        <button disabled={busy} onClick={() => void action(async () => { await ownerAction("merge"); window.location.assign("/"); })}>Merge into my cart</button>
        <button disabled={busy} onClick={() => void action(async () => {
          await request(`/groups/${groupId}/revoke`, owner, { method: "POST" });
          window.location.assign("/group");
        })}>Revoke link</button>
      </div> : <>
        <button onClick={() => { if (data.your_preferences) {
          setName(data.your_preferences.name); setDiet(data.your_preferences.diet);
          setSelected(data.your_preferences.allergens);
        } setEditing(true); }}>Edit my preferences</button>
        <label className="field-label">Search menu<input value={search} onChange={e => setSearch(e.target.value)}/></label>
        {data.menu.filter(d => d.name.toLowerCase().includes(search.toLowerCase())).map(d =>
          <div className="cart-line" key={d.id}><div><b>{d.name}</b><small>₹{d.price} {d.blocked_reason && `· ${d.blocked_reason}`}</small></div>
            <button disabled={busy || !!d.blocked_reason} onClick={() => void action(() => quantity(d.id,
              (data.items.find(i => i.own && i.dish_id === d.id)?.quantity || 0) + 1))}>Add</button></div>)}
      </>}
    </section>}
  </main>;
}
