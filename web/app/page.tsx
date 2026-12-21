"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowRight, ArrowUpRight, Check, ChevronDown, CircleHelp, Clock3, LogOut, MapPin,
  MessageCircle, Send, Settings2, ShoppingBag, Sparkles, UtensilsCrossed, X, Plus, Zap, Leaf, Flame, Salad } from "lucide-react";
import { Cart, Order, Profile, request, streamChat, StreamEvent } from "../components/api";

const cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const cityCenters: Record<string, [number, number]> = { Bengaluru: [12.9716, 77.5946], Mumbai: [19.076, 72.8777], Delhi: [28.6139, 77.209], Hyderabad: [17.385, 78.4867], Chennai: [13.0827, 80.2707], Pune: [18.5204, 73.8567] };
const allergens = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];
const blank: Profile = { city: "Bengaluru", lat: 12.9716, lng: 77.5946, diet: "veg", allergens: [], budget: 500 };

type Message = { role: "user" | "assistant"; text: string; trace?: StreamEvent[] };
type Screen = "chat" | "profile" | "orders";
const money = (value: number) => `₹${value.toLocaleString("en-IN")}`;
const label = (value: string) => value.replaceAll("_", " ");

function ProfileFields({ value, onChange }: { value: Profile; onChange: (p: Profile) => void }) {
  const update = (field: keyof Profile, next: string | number | string[]) => onChange({ ...value, [field]: next });
  return <div className="profile-fields">
    <div className="form-grid">
      <label>City<select value={value.city} onChange={e => { const city = e.target.value; onChange({ ...value, city, lat: cityCenters[city][0], lng: cityCenters[city][1] }); }}>{cities.map(city => <option key={city}>{city}</option>)}</select></label>
      <label>Diet<select value={value.diet} onChange={e => update("diet", e.target.value)}><option value="veg">Vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-vegetarian</option></select></label>
      <label>Latitude<input type="number" step="any" min="-90" max="90" required value={value.lat} onChange={e => update("lat", Number(e.target.value))}/></label>
      <label>Longitude<input type="number" step="any" min="-180" max="180" required value={value.lng} onChange={e => update("lng", Number(e.target.value))}/></label>
      <label>Default budget (₹)<input type="number" min="1" required value={value.budget} onChange={e => update("budget", Number(e.target.value))}/></label>
    </div>
    <fieldset><legend>Allergens to avoid</legend><div className="allergen-grid">{allergens.map(a =>
      <label className="check" key={a}><input type="checkbox" checked={value.allergens.includes(a)}
        onChange={e => update("allergens", e.target.checked ? [...value.allergens, a] : value.allergens.filter(x => x !== a))}/>{label(a)}</label>)}</div></fieldset>
    <p className="helper">Coordinates start at the city centre. Update them to your delivery location for an accurate ETA.</p>
  </div>;
}

function Auth({ onAuth }: { onAuth: (token: string) => void }) {
  const [signup, setSignup] = useState(false);
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [challengeId, setChallengeId] = useState("");
  const [demoOtp, setDemoOtp] = useState("");
  const [pin, setPin] = useState("");
  const [name, setName] = useState("");
  const [profile, setProfile] = useState<Profile>(blank);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: React.FormEvent) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      if (step === 1) {
        const data = await request<{ challenge_id: string; demo: boolean; demo_otp?: string }>("/auth/otp/request", undefined, {
          method: "POST", body: JSON.stringify({ phone, purpose: signup ? "signup" : "login" }),
        });
        setChallengeId(data.challenge_id); setDemoOtp(data.demo_otp || ""); setStep(2); return;
      }
      if (step === 2) {
        await request("/auth/otp/verify", undefined, { method: "POST", body: JSON.stringify({ challenge_id: challengeId, otp }) });
        setStep(3); return;
      }
      const data = await request<{ token: string }>(signup ? "/auth/signup" : "/auth/login", undefined, {
        method: "POST", body: JSON.stringify(signup
          ? { phone, challenge_id: challengeId, pin, name, profile }
          : { phone, challenge_id: challengeId, pin }),
      });
      onAuth(data.token);
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to sign in."); }
    finally { setBusy(false); }
  }
  function switchMode() { setSignup(!signup); setStep(1); setPhone(""); setOtp(""); setChallengeId(""); setDemoOtp(""); setPin(""); setName(""); setError(""); }
  return <main className="auth-page"><div className="auth-brand"><span className="brand-icon"><Sparkles size={21}/></span><strong>twiggy<span>genie</span></strong></div>
    <section className="auth-card"><div className="eyebrow"><span className="dot"/> YOUR TABLE IS READY</div>
      <h1>{signup ? "Good food starts here." : "Welcome back."}</h1>
      <p>{step === 1 ? "Enter your Indian mobile number to get a one-time code." : step === 2 ? "Verify the code we sent to your phone." : signup ? "Choose your PIN and tell Genie what you like." : "Enter your 6-digit PIN to continue."}</p>
      <form onSubmit={submit} className="auth-form">
        {step === 1 && <label>Indian mobile number<input type="tel" inputMode="numeric" autoComplete="tel" required value={phone} onChange={e => setPhone(e.target.value)} placeholder="98765 43210"/></label>}
        {step === 2 && <><label>One-time password<input type="text" inputMode="numeric" autoComplete="one-time-code" required minLength={6} maxLength={6} value={otp} onChange={e => setOtp(e.target.value.replace(/\D/g, ""))} placeholder="6 digits"/></label>{demoOtp && <p className="demo-otp" role="status">DEMO OTP: <strong>{demoOtp}</strong> (shown for local testing)</p>}</>}
        {step === 3 && <><label>6-digit PIN<input type="password" inputMode="numeric" autoComplete="new-password" required minLength={6} maxLength={6} value={pin} onChange={e => setPin(e.target.value.replace(/\D/g, ""))} placeholder="••••••"/></label>{signup && <><label>Your name<input type="text" autoComplete="name" required value={name} onChange={e => setName(e.target.value)} placeholder="What should Genie call you?"/></label><ProfileFields value={profile} onChange={setProfile}/></>}</>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button-primary wide" disabled={busy}>{busy ? "One moment..." : step === 1 ? "Send OTP" : step === 2 ? "Verify OTP" : signup ? "Create account" : "Sign in"} <ArrowRight size={16}/></button>
      </form>
      {step > 1 && <button className="auth-back" onClick={() => { setStep(step === 3 ? 2 : 1); setError(""); }}>← Back</button>}
      <div className="auth-switch">{signup ? "Already have an account?" : "New to Twiggy Genie?"} <button onClick={switchMode}>{signup ? "Sign in" : "Create an account"}</button></div>
    </section><p className="auth-footer">A little help for your next great meal.</p>
  </main>;
}

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [screen, setScreen] = useState<Screen>("chat");
  const [cart, setCart] = useState<Cart | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [orderId, setOrderId] = useState("");
  const [order, setOrder] = useState<Order | null>(null);
  const [pending, setPending] = useState(false);
  const [mood, setMood] = useState("For you");
  const abort = useRef<AbortController | null>(null);
  const messageEnd = useRef<HTMLDivElement>(null);

  useEffect(() => { setToken(sessionStorage.getItem("twiggy_token")); setReady(true); }, []);
  const refreshCart = useCallback(async (auth: string) => {
    try { setCart(await request<Cart>("/cart", auth)); } catch (e) { setNotice(e instanceof Error ? e.message : "Could not load cart."); }
  }, []);
  useEffect(() => {
    if (!token) return;
    let active = true;
    request<Profile>("/profile", token).then(p => { if (active) setProfile(p); })
      .catch(() => { if (active) { sessionStorage.removeItem("twiggy_token"); setToken(null); setProfile(null); } });
    refreshCart(token);
    return () => { active = false; };
  }, [token, refreshCart]);
  useEffect(() => { messageEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages]);
  useEffect(() => () => { abort.current?.abort(); }, []);

  function login(value: string) { sessionStorage.setItem("twiggy_token", value); setToken(value); setMessages([]); setSessionId(null); setNotice(""); }
  function logout() { abort.current?.abort(); sessionStorage.removeItem("twiggy_token"); setToken(null); setProfile(null); setMessages([]); setSessionId(null); setCart(null); setOrder(null); setOrderId(""); setPending(false); setBusy(false); }
  async function send(message: string) {
    if (!token || !message.trim() || busy) return;
    setInput(""); setBusy(true); setNotice("");
    setMessages(prev => [...prev, { role: "user", text: message }, { role: "assistant", text: "", trace: [] }]);
    const controller = new AbortController(); abort.current = controller;
    try {
      await streamChat(token, message, sessionId, event => {
        if (event.type === "session" && event.session_id) setSessionId(event.session_id);
        if (event.cart) setCart(event.cart);
        if (event.type === "done") setPending(Boolean(event.pending_confirmation));
        if (event.type === "tool_result" && event.name === "place_order" && event.ok && event.result && typeof event.result === "object") {
          const placed = event.result as Order; setOrder(placed); setOrderId(placed.order_id);
        }
        if (event.type === "error") setNotice(event.message || "The chat could not complete.");
        setMessages(prev => {
          const copy = [...prev], last = copy[copy.length - 1];
          if (!last || last.role !== "assistant") return prev;
          if (event.type === "delta") copy[copy.length - 1] = { ...last, text: last.text + (event.text || "") };
          if (["tool_call", "tool_result", "tool_rejected"].includes(event.type))
            copy[copy.length - 1] = { ...last, trace: [...(last.trace || []), event] };
          return copy;
        });
      }, controller.signal);
    } catch (e) {
      if (!controller.signal.aborted) { setNotice(e instanceof Error ? e.message : "Chat failed."); await refreshCart(token); setPending(false); }
    } finally { if (abort.current === controller) { abort.current = null; setBusy(false); } }
  }
  async function saveProfile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!token || !profile) return; setNotice("");
    try {
      const updated = await request<Profile>("/profile", token, { method: "PUT", body: JSON.stringify(profile) });
      setProfile(updated); setPending(false); await refreshCart(token); setNotice("Preferences saved.");
    } catch (e) { setNotice(e instanceof Error ? e.message : "Could not save preferences."); }
  }
  async function track(id: string, silent = false) {
    if (!token || !id.trim()) return;
    try { setOrder(await request<Order>(`/orders/${encodeURIComponent(id.trim())}`, token)); if (!silent) setNotice(""); }
    catch (e) { if (!silent) { setOrder(null); setNotice(e instanceof Error ? e.message : "Could not find order."); } }
  }
  useEffect(() => {
    if (!order || !token || ["DELIVERED", "CANCELLED"].includes(order.status)) return;
    const timer = setInterval(() => {
      request<Order>(`/orders/${encodeURIComponent(order.order_id)}`, token).then(setOrder).catch(() => {});
    }, 10000);
    return () => clearInterval(timer);
  }, [order, token]);
  async function cancelOrder() {
    if (!token || !order) return;
    try { setOrder(await request<Order>(`/orders/${encodeURIComponent(order.order_id)}/cancel`, token, { method: "POST" })); setNotice("Order cancelled."); }
    catch (e) { setNotice(e instanceof Error ? e.message : "Could not cancel order."); }
  }

  if (!ready) return <div className="loading">Loading your table...</div>;
  if (!token) return <Auth onAuth={login}/>;
  return <div className="app-shell">
    <aside className="sidebar"><div className="brand"><span className="brand-icon"><Sparkles size={19}/></span><strong>twiggy<span>genie</span></strong></div>
      <button className="new-chat" disabled={busy} onClick={() => { setScreen("chat"); setMessages([]); setSessionId(null); setPending(false); }}><Plus size={17}/> New conversation</button>
      <div className="side-section">EXPLORE</div><nav>
        <button className={screen === "chat" ? "nav-item active" : "nav-item"} onClick={() => setScreen("chat")}><MessageCircle size={18}/> Chat with Genie</button>
        <button className={screen === "orders" ? "nav-item active" : "nav-item"} onClick={() => setScreen("orders")}><ShoppingBag size={18}/> Your orders</button>
        <button className={screen === "profile" ? "nav-item active" : "nav-item"} onClick={() => setScreen("profile")}><Settings2 size={18}/> Preferences</button>
      </nav>
      <div className="side-bottom"><div className="side-callout"><span className="callout-star">✳</span><p>A little more<br/>delicious.</p><span>Good food, good mood, all you.</span></div>
        <button className="logout" onClick={logout}><LogOut size={17}/> Sign out</button></div>
    </aside>
    <main className="main-area">
      <header className="topbar"><div><span className="page-kicker">YOUR FOOD COMPANION</span><div className="top-title">{screen === "chat" ? "Chat with Genie" : screen === "orders" ? "Your orders" : "Your preferences"}</div></div>
        <div className="top-actions"><span className="location"><MapPin size={15}/> {profile?.city || "Your city"}</span><button className="avatar" onClick={() => setScreen("profile")} aria-label="Open preferences"><Settings2 size={17}/></button></div>
      </header>
      {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice("")} aria-label="Dismiss"><X size={16}/></button></div>}
      {screen === "chat" && <div className="workspace"><section className="chat-area">
        {messages.length === 0 ? <div className="welcome">
          <div className="welcome-hero"><div className="hero-copy"><div className="hero-badge"><Sparkles size={13}/> YOUR PERSONAL FOOD GENIE</div><h1>Good food.<br/><em>Great mood.</em></h1><p>Tell me what you&apos;re craving. I&apos;ll bring the delicious ideas.</p><div className="hero-scribble" aria-hidden="true">✳</div></div><div className="hero-image" role="img" aria-label="A colourful Indian meal with dosa and chutneys"/></div>
          <div className="discover-heading"><div><div className="eyebrow">LET&apos;S FIND YOUR NEXT FAVOURITE</div><h2>What&apos;s the vibe?</h2></div><span>Pick a mood to get started <ArrowRight size={15}/></span></div>
          <div className="mood-tabs" aria-label="Food inspiration">{["For you", "Comfort food", "Veggie", "Bring the heat"].map((option, i) => <button key={option} className={mood === option ? "mood active" : "mood"} onClick={() => setMood(option)} aria-pressed={mood === option}>{i === 0 ? <Sparkles size={15}/> : i === 1 ? <UtensilsCrossed size={15}/> : i === 2 ? <Leaf size={15}/> : <Flame size={15}/>} {option}</button>)}</div>
          <div className="suggestions"><div>{(mood === "Comfort food" ? ["Find me a comforting biryani", "Something warm and filling"] : mood === "Veggie" ? ["Something vegetarian under ₹300", "Find a Jain meal"] : mood === "Bring the heat" ? ["Find something spicy under ₹300", "I want a spicy dinner"] : ["Something vegetarian under ₹300", "Find me a comforting biryani", "A mild dinner, please"]).map((s, i) => <button key={s} onClick={() => send(s)} disabled={busy}><span className={"suggest-icon icon-" + i}>{i === 0 ? <Salad size={21}/> : i === 1 ? <UtensilsCrossed size={21}/> : <Zap size={21}/>}</span><span><small>ASK GENIE</small><strong>{s}</strong></span><ArrowUpRight className="suggest-arrow" size={18}/></button>)}</div></div>
        </div> : <div className="conversation">{messages.map((m, i) => <div className={`message-row ${m.role}`} key={i}>
          {m.role === "assistant" && <div className="message-icon"><Sparkles size={16}/></div>}
          <div className="message-content">{m.role === "assistant" && <div className="message-name">GENIE</div>}
            {m.text && <div className="bubble">{m.role === "assistant" ? <div className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml>{m.text}</ReactMarkdown></div> : m.text}</div>}
            {m.trace && m.trace.length > 0 && <details className="trace"><summary><span>Activity</span> <ChevronDown size={14}/></summary>
              {m.trace.map((e, index) => <div className="trace-entry" key={index}><span className={e.ok === false || e.type === "tool_rejected" ? "trace-dot error-dot" : "trace-dot"}/><div><strong>{label(e.name || "tool")}</strong><span>{e.type === "tool_call" ? "Called" : e.type === "tool_rejected" ? "Blocked" : e.ok ? "Completed" : "Error"}</span>
                <details><summary>Details</summary><pre>{JSON.stringify(e.type === "tool_call" ? e.arguments : e.result, null, 2)}</pre></details></div></div>)}</details>}
            {!m.text && busy && i === messages.length - 1 && <div className="thinking"><span/><span/><span/> Finding a good fit</div>}
          </div></div>)}<div ref={messageEnd}/></div>}
        <div className="composer-wrap"><form className="composer" onSubmit={e => { e.preventDefault(); send(input); }}><input value={input} onChange={e => setInput(e.target.value)} disabled={busy} placeholder="Ask me anything about food..." aria-label="Message Genie" maxLength={4000}/><button disabled={busy || !input.trim()} aria-label="Send message"><Send size={17}/></button></form><p>Genie checks your preferences before suggesting or ordering.</p></div>
      </section>
      <aside className="cart-panel"><div className="cart-top"><div><div className="eyebrow">YOUR ORDER</div><h2>Current cart <span>{cart?.items.reduce((sum, item) => sum + item.quantity, 0) || 0}</span></h2></div><div className="cart-icon"><ShoppingBag size={20}/></div></div>
        {cart?.items.length ? <div className="cart-filled"><div className="restaurant-label"><UtensilsCrossed size={15}/> {cart.restaurant_name}</div>{cart.items.map(item => <div className="cart-item" key={item.dish_id}><div className="item-count">{item.quantity}×</div><div><strong>{item.name}</strong><small>{money(item.price)} each · Spice {item.spice_level}/5</small>{item.blocked_reason && <small className="error">{label(item.blocked_reason)}</small>}</div><b>{money(item.subtotal)}</b></div>)}
          <div className="cart-divider"/><div className="total-row"><span>Item total</span><strong>{money(cart.total)}</strong></div><div className="total-row muted"><span>Delivery &amp; fees</span><span>₹0</span></div><div className="cart-divider"/><div className="total-row total"><span>Total</span><strong>{money(cart.total)}</strong></div>
          {cart.eta_minutes !== null && <div className="eta"><Clock3 size={16}/> Estimated delivery <strong>{Math.ceil(cart.eta_minutes)} min</strong></div>}
          {cart.warning && <p className="warning">{cart.warning}</p>}
          {pending && <div className="pending"><CircleHelp size={17}/><div>Review the preview in chat, then confirm.<button disabled={busy} onClick={() => send("yes")}>Confirm in chat <ArrowRight size={15}/></button></div></div>}
        </div> : <div className="empty-cart"><div className="empty-illustration"><ShoppingBag size={38} strokeWidth={1.25}/><span>✳</span></div><h3>Your next favourite<br/>starts here.</h3><p>Ask Genie for a little inspiration. Your picks will land right here.</p><button className="empty-action" onClick={() => { setScreen("chat"); document.querySelector<HTMLInputElement>("[aria-label='Message Genie']")?.focus(); }}>Let&apos;s find food <ArrowRight size={15}/></button></div>}
        <div className="cart-foot"><span className="foot-icon"><Check size={14}/></span><div><strong>Made for your preferences</strong><p>Your dietary needs are considered with every order.</p></div></div>
      </aside></div>}
      {screen === "profile" && <div className="inner-page"><div className="page-heading"><div className="eyebrow"><span className="dot"/> MAKE IT YOURS</div><h1>Your preferences</h1><p>Help Genie choose food that works for you.</p></div>
        {profile && <form className="surface profile-card" onSubmit={saveProfile}><div className="surface-head"><div><h2>Food &amp; delivery</h2><p>These details apply to your orders.</p></div><Settings2 size={19}/></div><ProfileFields value={profile} onChange={setProfile}/><button className="button-primary">Save preferences <ArrowRight size={16}/></button></form>}
      </div>}
      {screen === "orders" && <div className="inner-page"><div className="page-heading"><div className="eyebrow"><span className="dot"/> FOLLOW ALONG</div><h1>Your orders</h1><p>Check in on your order&apos;s journey.</p></div>
        <div className="surface order-card"><form className="order-lookup" onSubmit={e => {e.preventDefault(); track(orderId);}}><label>Order ID<input value={orderId} onChange={e => setOrderId(e.target.value)} placeholder="Paste your order ID" required/></label><button className="button-primary">Track order <ArrowRight size={16}/></button></form>
          {order ? <div className="order-result"><div className="surface-head"><div><span className="status-pill">{label(order.status)}</span><h2>Order {order.order_id}</h2></div><strong>{money(order.total)}</strong></div>
            <div className="timeline">{order.events.map((event, i) => <div key={i}><span className="timeline-dot"/><div><strong>{label(event.status)}</strong><p>{new Date(event.timestamp * 1000).toLocaleString()}</p></div></div>)}</div>
            {order.items.map(item => <div className="order-item" key={item.dish_id}><span>{item.quantity} × {item.name}</span><b>{money(item.subtotal)}</b></div>)}
            {["PLACED", "ACCEPTED"].includes(order.status) && <button className="cancel" onClick={cancelOrder}>Cancel order</button>}</div>
          : <div className="order-empty"><ShoppingBag size={26}/><p>Enter an order ID to see its status.</p></div>}</div>
      </div>}
    </main>
  </div>;
}
