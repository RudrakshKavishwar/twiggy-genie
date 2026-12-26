"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ChatReply from "../components/ChatReply";
import VoiceControls from "../components/VoiceControls";
import GroupStart from "../components/GroupStart";
import DemoPayment from "../components/DemoPayment";
import FoodIllustration from "../components/FoodIllustration";
import CuisineArt, { avatarTone, cuisineTheme } from "../components/CuisineArt";
import RestaurantDirectory from "../components/RestaurantDirectory";
import { Badge, Skeleton, EmptyState, Stepper } from "../components/ui";
import { AppNav, Sheet, Toast } from "../components/ui";
import { ArrowLeft, ArrowRight, Check, ChevronDown, Clock3, Compass, Crosshair, Flame, Leaf, LogOut, MapPin, MessageCircle, Minus, Navigation, Plus, Search, Send, Settings2, ShoppingBag, Sparkles, Star, Store, Utensils, X, Zap } from "lucide-react";
import { ApiError, Cart, Dish, Menu, Order, Profile, Restaurant, Suggestions, request, streamChat, streamOrder, StreamEvent } from "../components/api";

const cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const orderAgreements = new Set(["yes", "yes please", "confirm", "confirmed", "place it", "place order", "place the order", "haan", "ha", "haan please", "theek hai", "kar do", "go ahead", "yes, confirm", "yes, please", "yes confirm", "confirm please", "order it"]);
const isOrderAgreement = (text: string) => orderAgreements.has(text.trim().toLowerCase().replace(/[.!]+$/, "").replace(/\s+/g, " "));
const cityCenters: Record<string, [number, number]> = { Bengaluru: [12.9716, 77.5946], Mumbai: [19.076, 72.8777], Delhi: [28.6139, 77.209], Hyderabad: [17.385, 78.4867], Chennai: [13.0827, 80.2707], Pune: [18.5204, 73.8567] };
const allergens = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];
const blank: Profile = { city: "Bengaluru", lat: 12.9716, lng: 77.5946, diet: "veg", allergens: [], budget: 500 };
const money = (value: number) => `₹${value.toLocaleString("en-IN")}`;
const label = (value: string) => value.replaceAll("_", " ");

function locateAddress(profile: Profile, setProfile: (value: Profile) => void,
  setError: (value: string) => void, setLocating: (value: boolean) => void) {
  if (!navigator.geolocation) { setError("Location is unavailable. Choose a city below."); return; }
  setLocating(true);
  setError("");
  navigator.geolocation.getCurrentPosition(async position => {
    const lat = position.coords.latitude;
    const lng = position.coords.longitude;
    try {
      const response = await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${lat}&lon=${lng}`, { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error("Reverse geocoding failed");
      const data = await response.json();
      const raw = String(data?.address?.city || data?.address?.town || "").toLowerCase();
      const city = cities.find(value => raw.includes(value.toLowerCase()) || (value === "Bengaluru" && raw.includes("bangalore")));
      if (city) setProfile({ ...profile, city, lat, lng });
      else setError("Choose one of Genie’s six supported cities.");
    } catch { setError("Could not find your city. Choose it manually."); }
    setLocating(false);
  }, () => { setLocating(false); setError("Location permission was denied. Choose your city manually."); });
}
type Message = { role: "user" | "assistant"; text: string; trace?: StreamEvent[] };
type Screen = "home" | "chat" | "restaurants" | "restaurant" | "orders" | "profile" | "checkout";

function artFor(cuisine: string) { const c = cuisine.toLowerCase(); return c.includes("south") ? "art-lime" : c.includes("chinese") ? "art-coral" : c.includes("cafe") ? "art-plum" : c.includes("dessert") ? "art-peach" : c.includes("north") || c.includes("indian") ? "art-saffron" : "art-indigo"; }
function Progress({ step, total }: { step: number; total: number }) { return <div className="progress-wrap"><div className="progress-label"><span>STEP {step} OF {total}</span><span>{Math.round(step / total * 100)}%</span></div><div className="progress"><i style={{ width: `${step / total * 100}%` }}/></div></div>; }

type PreferenceSection = "diet" | "allergens" | "budget" | "all";
function PreferenceStep({ profile, setProfile, section = "all" }: {
  profile: Profile; setProfile: (p: Profile) => void; section?: PreferenceSection;
}) {
  const diets = [
    { id: "veg", icon: <Leaf size={20}/>, title: "Vegetarian", text: "Plant-forward picks" },
    { id: "jain", icon: <Sparkles size={20}/>, title: "Jain", text: "Jain-friendly, no root veg" },
    { id: "eggetarian", icon: <Sparkles size={20}/>, title: "Eggetarian", text: "Vegetarian plus egg" },
    { id: "nonveg", icon: <Flame size={20}/>, title: "Non-vegetarian", text: "All dietary types" },
  ];
  return <div className="onboard-section">
    {section === "all" && <><p className="section-eyebrow">YOUR FOOD VIBE</p><h2>Food preferences</h2>
      <p className="subcopy">These preferences shape every suggestion and order.</p></>}
    {(section === "diet" || section === "all") && <fieldset className="preference-group">
      <legend>Diet</legend><div className="radio-cards">{diets.map(d =>
        <button key={d.id} type="button" role="radio" aria-checked={profile.diet === d.id}
          className={profile.diet === d.id ? "radio-card selected" : "radio-card"}
          onClick={() => setProfile({ ...profile, diet: d.id })}>
          <span className="icon-orb">{d.icon}</span><span><b>{d.title}</b><small>{d.text}</small></span>
          {profile.diet === d.id && <Check size={17}/>}
        </button>)}</div>
    </fieldset>}
    {(section === "allergens" || section === "all") && <fieldset className="preference-group">
      <legend>Allergens to avoid</legend><p className="subcopy">Select all that apply. Leave unselected if none.</p>
      <div className="chips">{allergens.map(a => <button key={a} type="button"
        aria-pressed={profile.allergens.includes(a)} className={profile.allergens.includes(a) ? "chip selected" : "chip"}
        onClick={() => setProfile({ ...profile, allergens: profile.allergens.includes(a) ?
          profile.allergens.filter(x => x !== a) : [...profile.allergens, a] })}>
        {profile.allergens.includes(a) && <Check size={14}/>} {label(a)}
      </button>)}</div>
    </fieldset>}
    {(section === "budget" || section === "all") && <fieldset className="preference-group">
      <legend>Usual budget</legend><p className="subcopy">A default per-order target in rupees.</p>
      <div className="budget-chips">{[300, 500, 800, 1200].map(value => <button key={value} type="button"
        aria-pressed={profile.budget === value} className={profile.budget === value ? "budget-chip selected" : "budget-chip"}
        onClick={() => setProfile({ ...profile, budget: value })}>{money(value)}</button>)}</div>
      <label className="field-label">Custom budget<input type="number" min="1" max="100000" value={profile.budget}
        onChange={e => setProfile({ ...profile, budget: Number(e.target.value) })}/></label>
    </fieldset>}
  </div>;
}

function AddressStep({ profile, setProfile, locate, locating }: {
  profile: Profile; setProfile: (p: Profile) => void; locate: () => void; locating: boolean;
}) {
  return <div className="onboard-section address-step">
    <button type="button" className="location-button" onClick={locate} disabled={locating}>
      <span className="icon-orb"><Crosshair size={20}/></span>
      <span><b>{locating ? "Finding your location…" : "Detect my location"}</b><small>Use GPS to set your delivery point</small></span>
      <ArrowRight size={18}/>
    </button>
    <div className="address-divider"><span>or choose manually</span></div>
    <label className="field-label">Supported city
      <select value={profile.city} onChange={e => {
        const city = e.target.value;
        setProfile({ ...profile, city, lat: cityCenters[city][0], lng: cityCenters[city][1] });
      }}>{cities.map(city => <option key={city}>{city}</option>)}</select>
    </label>
    <details className="coordinate-details">
      <summary>Edit delivery coordinates</summary>
      <div className="coord-grid">
        <label className="field-label">Latitude<input type="number" step="any" min="-90" max="90" required
          value={profile.lat} onChange={e => setProfile({ ...profile, lat: Number(e.target.value) })}/></label>
        <label className="field-label">Longitude<input type="number" step="any" min="-180" max="180" required
          value={profile.lng} onChange={e => setProfile({ ...profile, lng: Number(e.target.value) })}/></label>
      </div>
    </details>
    <p className="privacy-note"><Navigation size={15}/> Location helps estimate your delivery time.</p>
  </div>;
}

function Welcome({ onStart }: { onStart: (signup: boolean) => void }) { return <main className="welcome-screen"><div className="welcome-glow glow-one"/><div className="welcome-glow glow-two"/><header className="welcome-logo"><span><Sparkles size={20}/></span> twiggy<strong>genie</strong></header><div className="welcome-art"><FoodIllustration className="welcome-plate"/></div><section className="welcome-copy"><p className="section-eyebrow light">YOUR FOOD COMPANION</p><h1>Good food.<br/><em>Great mood.</em></h1><p>Tell Genie what you&apos;re craving. We&apos;ll find a delicious, safe match in your city.</p><div className="welcome-actions"><button className="button orange" onClick={() => onStart(true)}>Sign up <ArrowRight size={17}/></button><button className="button ghost" onClick={() => onStart(false)}>Log in <ArrowRight size={17}/></button></div><small className="demo-note">Phone number sign-in · Secure OTP · Your preferences, always respected</small></section></main>; }

function Auth({ signup, onAuth, onBack, onSignup, initialPhone = "" }: { signup: boolean; onAuth: (token: string, phone: string, name?: string) => void; onBack: () => void; onSignup: (phone: string) => void; initialPhone?: string }) {
  const total = signup ? 8 : 3;
  const [step, setStep] = useState(1);
  const [phone, setPhone] = useState(initialPhone);
  const [needsSignup, setNeedsSignup] = useState(false);
  const [otp, setOtp] = useState("");
  const [pin, setPin] = useState("");
  const [pinConfirm, setPinConfirm] = useState("");
  const [pinSetup, setPinSetup] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [challengeId, setChallengeId] = useState("");
  const [demoOtp, setDemoOtp] = useState("");
  const [name, setName] = useState("");
  const [profile, setProfile] = useState<Profile>(blank);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [locating, setLocating] = useState(false);
  function locate() { locateAddress(profile, setProfile, setError, setLocating); }
  async function next(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      if (step === 1) {
        const d = await request<{ challenge_id: string; demo: boolean; demo_otp?: string }>("/auth/otp/request", undefined, {
          method: "POST", body: JSON.stringify({ phone, purpose: resetting ? "reset_pin" : signup ? "signup" : "login" })
        });
        setChallengeId(d.challenge_id); setDemoOtp(d.demo ? d.demo_otp || "" : ""); setOtp(""); setStep(2); return;
      }
      if (step === 2) {
        const verified = await request<{ registered?: boolean | null }>("/auth/otp/verify", undefined, { method: "POST", body: JSON.stringify({ challenge_id: challengeId, otp }) });
        if (!signup && verified.registered === false) {
          setNeedsSignup(true); setError("No account was found for this verified number in this environment."); return;
        }
        setStep(3); return;
      }
      if (step === 3 && !signup) {
        if (resetting) {
          if (pin !== pinConfirm) { setError("PINs must match."); return; }
          await request("/auth/pin/reset", undefined, { method: "POST", body: JSON.stringify({ phone, challenge_id: challengeId, pin }) });
          setResetting(false); setPin(""); setPinConfirm(""); setChallengeId(""); setDemoOtp(""); setStep(1);
          setNotice("PIN updated. Request a new OTP to sign in."); return;
        }
        if (pinSetup && pin !== pinConfirm) { setError("PINs must match."); return; }
        try {
          const d = await request<{ token: string }>(pinSetup ? "/auth/pin/setup" : "/auth/login", undefined, {
            method: "POST", body: JSON.stringify({ phone, challenge_id: challengeId, pin })
          });
          setPin(""); setPinConfirm(""); onAuth(d.token, phone); return;
        } catch (e) {
          if (e instanceof ApiError && e.code === "PIN_SETUP_REQUIRED") {
            setPinSetup(true); setPin(""); setPinConfirm(""); return;
          }
          throw e;
        }
      }
      if (step === 3 && signup && pin !== pinConfirm) { setError("PINs must match."); return; }
      if (step < total) { setStep(step + 1); return; }
      const d = await request<{ token: string }>("/auth/signup", undefined, {
        method: "POST", body: JSON.stringify({ phone, challenge_id: challengeId, pin, name, profile })
      });
      setPin(""); setPinConfirm(""); onAuth(d.token, phone, name);
    } catch (e) { setError(e instanceof Error ? e.message : "We could not continue."); }
    finally { setBusy(false); }
  }
  const titles = ["", resetting ? "Reset your PIN." : "Your number, please.", "Check your messages.", signup || pinSetup || resetting ? "Set your PIN." : "Enter your PIN.", "What should we call you?",
    "Choose your diet.", "Any food allergies?", "Set your usual budget.", "Delivery location."];
  const descriptions = ["", "Enter your Indian mobile number to receive a one-time code.",
    "Enter the six-digit code to keep going.", signup || pinSetup || resetting ? "Choose a private six-digit PIN." : "Enter your six-digit PIN to sign in.", "We’ll use your first name to greet you.",
    "Genie will use this when finding dishes for you.", "Select anything you need Genie to avoid.",
    "Choose a suggested amount or enter your own.", "Detect your location or select a supported city."];
  const title = titles[step];
  const description = descriptions[step];
  return <main className="auth-screen">
    <header className="auth-top">
      <button className="back-button" onClick={step === 1 ? resetting ? () => { setResetting(false); setError(""); } : onBack : () => {
        setError(""); setNeedsSignup(false);
        if (step === 3) { setPin(""); setPinConfirm(""); setPinSetup(false); }
        if (step === 2) { setChallengeId(""); setDemoOtp(""); setOtp(""); }
        setStep(step - 1);
      }}><ArrowLeft size={18}/> Back</button>
      <span className="welcome-logo dark"><Sparkles size={16}/> twiggy<strong>genie</strong></span>
    </header>
    <section className="auth-panel">
      <Progress step={step} total={total}/>
      <div className="auth-heading"><span className="step-kicker">{signup ? "LET US SET UP YOUR TABLE" : "WELCOME BACK"}</span>
        <h1>{title}</h1><p>{description}</p></div>
      <form onSubmit={next} className="auth-form">
        {step === 1 && <label className="field-label">Indian mobile number
          <input autoFocus type="tel" inputMode="numeric" required value={phone}
            onChange={e => setPhone(e.target.value)} placeholder="98765 43210"/></label>}
        {step === 2 && <><label className="field-label">One-time password
          <input autoFocus inputMode="numeric" pattern="[0-9]{6}" minLength={6} maxLength={6} required
            value={otp} onChange={e => setOtp(e.target.value.replace(/\D/g, ""))} placeholder="6-digit code"/></label>
          {demoOtp && <div className="demo-otp"><span>DEMO OTP</span><b>{demoOtp}</b><small>Shown for local testing</small></div>}</>}
        {step === 3 && <><label className="field-label">Six-digit PIN
          <input autoFocus type="password" inputMode="numeric" autoComplete={signup || pinSetup || resetting ? "new-password" : "current-password"}
            pattern="[0-9]{6}" minLength={6} maxLength={6} required value={pin}
            onChange={e => setPin(e.target.value.replace(/\D/g, ""))} placeholder="Enter PIN"/></label>
          {(signup || pinSetup || resetting) && <label className="field-label">Confirm PIN
            <input type="password" inputMode="numeric" autoComplete="new-password" pattern="[0-9]{6}" minLength={6}
              maxLength={6} required value={pinConfirm} onChange={e => setPinConfirm(e.target.value.replace(/\D/g, ""))}/></label>}
          {!signup && !pinSetup && !resetting && <button type="button" className="back-button" onClick={() => {
            setResetting(true); setStep(1); setPin(""); setPinConfirm(""); setChallengeId(""); setDemoOtp(""); setError(""); setNotice("");
          }}>Forgot PIN?</button>}</>}
        {signup && step === 4 && <label className="field-label">Your name
          <input autoFocus required value={name} onChange={e => setName(e.target.value)} placeholder="What should Genie call you?"/></label>}
        {signup && step === 5 && <PreferenceStep profile={profile} setProfile={setProfile} section="diet"/>}
        {signup && step === 6 && <PreferenceStep profile={profile} setProfile={setProfile} section="allergens"/>}
        {signup && step === 7 && <PreferenceStep profile={profile} setProfile={setProfile} section="budget"/>}
        {signup && step === 8 && <AddressStep profile={profile} setProfile={setProfile} locate={locate} locating={locating}/>}
        {error && <p className="error" role="alert">{error}</p>}
        {needsSignup && <button type="button" className="button orange wide" onClick={() => onSignup(phone)}>Sign up with this number <ArrowRight size={17}/></button>}
        {notice && <p role="status">{notice}</p>}
        <button className="button orange wide" disabled={busy}>{busy ? "One moment..." : step === 1 ? "Send OTP" :
          step === 2 ? "Verify OTP" : resetting && step === 3 ? "Update PIN" : !signup && step === 3 ? "Log in" : step === total ? "Create my table" : "Continue"}<ArrowRight size={17}/></button>
      </form>
    </section>
  </main>;
}

function RestaurantCard({ restaurant, onOpen }: { restaurant: Restaurant; onOpen: () => void }) {
  return <button className="restaurant-card" onClick={onOpen}>
    <div className={`card-art tone-art-${avatarTone(restaurant.name)}`}>
      <CuisineArt theme={cuisineTheme(restaurant.cuisine)} className="card-plate"/>
      <span className="art-label">{restaurant.cuisine}</span>
      <span className="art-status"><Badge tone={restaurant.is_open ? "success" : "danger"}>{restaurant.is_open ? "Open" : "Closed"}</Badge></span>
    </div>
    <div className="card-body">
      <div className="card-title"><h3>{restaurant.name}</h3><span><Star size={13} fill="currentColor"/> {restaurant.rating.toFixed(1)}</span></div>
      <p><Clock3 size={14}/> {restaurant.dishes?.length ? `From ${Math.ceil(Math.min(...restaurant.dishes.map(d => d.eta_minutes)))} min` : restaurant.open_hours}</p>
      {restaurant.dishes?.[0] && <small>From {money(restaurant.dishes[0].price)}</small>}
    </div>
  </button>;
}

function DishCard({ dish, add, quantity = 0, onMinus, onPlus }: {
  dish: Dish; add: () => void; quantity?: number; onMinus?: () => void; onPlus?: () => void;
}) {
  return <article className="dish-card">
    <div className={`dish-art ${dish.veg_type === "veg" ? "dish-green" : "dish-warm"}`}><Utensils size={22}/><span>{dish.veg_type}</span></div>
    <div className="dish-info">
      <div className="dish-top"><h3>{dish.name}</h3><b>{money(dish.price)}</b></div>
      <p><Star size={13}/> {dish.rating.toFixed(1)} · Spice {dish.spice_level}/5 · {dish.prep_minutes} min prep</p>
      <div className="allergen-tags">{dish.allergens.length ? dish.allergens.map(a => <span key={a}>{label(a)}</span>) : <span>No listed allergens</span>}</div>
      <div className="dish-actions">{quantity > 0 ? <div className="qty">
        <button aria-label={`Remove one ${dish.name}`} onClick={onMinus}><Minus size={14}/></button><b>{quantity}</b>
        <button aria-label={`Add one ${dish.name}`} onClick={onPlus}><Plus size={14}/></button>
      </div> : <button className="add-dish" onClick={add} aria-label={`Add ${dish.name}`}>Add <Plus size={14}/></button>}</div>
    </div>
  </article>;
}

function MenuView({ menu, cart, onBack, onAdd, onChange }: {
  menu: Menu | null; restaurant?: Restaurant | null; cart: Cart | null; onBack: () => void;
  onAdd: (d: Dish) => void; onChange: (id: string, quantity: number) => void;
}) {
  const [tab, setTab] = useState("All");
  const tabs = ["All", "Vegetarian", "Egg", "Non-veg", "Unavailable"];
  const types: Record<string, string> = { Vegetarian: "veg", Egg: "egg", "Non-veg": "nonveg" };
  const dishes = menu?.dishes.filter(d => tab === "All" || d.veg_type === types[tab]) || [];
  return <section className="content menu-view">
    <button className="back-link" onClick={onBack}><ArrowLeft size={16}/> All restaurants</button>
    {!menu ? <div className="menu-loading" aria-label="Loading menu"><Skeleton className="hero-skeleton"/><Skeleton className="card-skeleton"/></div> : <>
      <div className={`restaurant-hero tone-art-${avatarTone(menu.restaurant.name)}`}>
        <div><p className="section-eyebrow">{menu.restaurant.cuisine}</p><h2>{menu.restaurant.name}</h2>
          <p><Star size={15}/> {menu.restaurant.rating.toFixed(1)} · {menu.restaurant.open_hours}</p>
          <Badge tone={menu.restaurant.is_open ? "success" : "danger"}>{menu.restaurant.is_open ? "Open" : "Closed"}</Badge>
        </div><CuisineArt theme={cuisineTheme(menu.restaurant.cuisine)} className="menu-art"/>
      </div>
      <div className="section-intro"><p className="section-eyebrow">YOUR MENU</p><h2>Explore dishes</h2></div>
      <div className="menu-tabs" aria-label="Menu categories">{tabs.map(t =>
        <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>{t}</button>)}</div>
      {tab !== "Unavailable" && <div className="dish-grid">{dishes.map(d => {
        const qty = cart?.restaurant_id === menu.restaurant.id ? cart.items.find(i => i.dish_id === d.id)?.quantity || 0 : 0;
        return <DishCard key={d.id} dish={d} quantity={qty} add={() => onAdd(d)}
          onMinus={() => onChange(d.id, qty - 1)} onPlus={() => onChange(d.id, qty + 1)}/>;
      })}</div>}
      {(tab === "Unavailable" || tab === "All") && menu.blocked.length > 0 &&
        <details className="unavailable-section" open={tab === "Unavailable" || !menu.restaurant.is_open}>
          <summary>{menu.blocked.length} unavailable dishes</summary>
          <div className="blocked-list">{menu.blocked.map(d =>
        <div className="blocked-item" key={d.id}><div><b>{d.name}</b><small>{label(d.reason.toLowerCase())}</small></div>
          <Badge tone="danger">Unavailable</Badge></div>)}</div>
        </details>}
      {tab === "Unavailable" && !menu.blocked.length &&
        <EmptyState icon={<Check size={22}/>} title="No unavailable dishes">All listed dishes fit your current restrictions.</EmptyState>}
      {tab !== "All" && tab !== "Unavailable" && !dishes.length && <EmptyState icon={<Utensils size={24}/>} title="No matching dishes">Try another category.</EmptyState>}
    </>}
  </section>;
}

function CartPanel({ sessionId, cart, carts, onSelect, onChange, onCheckout }: { sessionId: string | null; cart: Cart | null; carts: Cart[]; onSelect: (id: string) => void; onChange: (dishId: string, quantity: number) => void; onCheckout: () => void }) { return <aside className="cart-panel"><div className="panel-kicker">YOUR ORDER</div><div className="cart-heading"><h2>Current cart</h2><span>{cart?.items.reduce((n, i) => n + i.quantity, 0) || 0}</span></div>{cart?.items.length ? <>{carts.length > 1 && <div className="cart-switcher"><label>Restaurant carts<select value={cart.restaurant_id || ""} onChange={e => onSelect(e.target.value)}>{carts.map(c => <option key={c.restaurant_id} value={c.restaurant_id || ""}>{c.restaurant_name} · {money(c.total)}</option>)}</select></label><small>Each restaurant checks out separately.</small></div>}<div className="cart-restaurant"><Store size={15}/> {cart.restaurant_name}</div><div className="cart-items">{cart.items.map(item => <div className="cart-line" key={item.dish_id}><div><b>{item.name}</b><small>{money(item.price)} · spice {item.spice_level}/5</small></div><div className="qty mini"><button aria-label={`Decrease ${item.name} quantity`} onClick={() => onChange(item.dish_id, item.quantity - 1)}><Minus size={12}/></button><b>{item.quantity}</b><button aria-label={`Increase ${item.name} quantity`} onClick={() => onChange(item.dish_id, item.quantity + 1)}><Plus size={12}/></button></div></div>)}</div><div className="cart-total"><span>Total</span><strong>{money(cart.total)}</strong></div>{cart.eta_minutes !== null && <div className="eta"><Clock3 size={15}/> ETA <b>{Math.ceil(cart.eta_minutes)} min</b></div>}{cart.warning && <p className="warning">{cart.warning}</p>}<button className="checkout-button" onClick={onCheckout}>Review &amp; checkout <ArrowRight size={15}/></button><GroupStart sessionId={sessionId}/></> : <div className="cart-empty"><ShoppingBag size={34}/><h3>Your cart is waiting.</h3><p>Ask Genie for something delicious and it&apos;ll appear here.</p></div>}<div className="cart-safe"><Check size={15}/><span>Matched to your preferences</span></div></aside>; }

export default function Home() {
  const [suggestions, setSuggestions] = useState<Suggestions | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [cartSheet, setCartSheet] = useState(false);
  const [trackedIds, setTrackedIds] = useState<string[]>([]);
  const [token, setToken] = useState<string | null>(null); const [ready, setReady] = useState(false); const [authMode, setAuthMode] = useState<boolean | null>(null); const [signupPhone, setSignupPhone] = useState(""); const [profile, setProfile] = useState<Profile | null>(null); const [screen, setScreen] = useState<Screen>("home"); const [restaurants, setRestaurants] = useState<Restaurant[]>([]); const [selectedRestaurant, setSelectedRestaurant] = useState<Restaurant | null>(null); const [menu, setMenu] = useState<Menu | null>(null); const [cart, setCart] = useState<Cart | null>(null); const [carts, setCarts] = useState<Cart[]>([]); const [checkoutPreview, setCheckoutPreview] = useState<Cart | null>(null); const [messages, setMessages] = useState<Message[]>([]); const [input, setInput] = useState(""); const [sessionId, setSessionId] = useState<string | null>(null); const [busy, setBusy] = useState(false); const [notice, setNotice] = useState(""); const [pending, setPending] = useState(false); const [order, setOrder] = useState<Order | null>(null); const [orderHistory, setOrderHistory] = useState<Order[]>([]); const [orderId, setOrderId] = useState(""); const abort = useRef<AbortController | null>(null);
  useEffect(() => { setToken(sessionStorage.getItem("twiggy_token")); setDisplayName(sessionStorage.getItem("twiggy_display_name") || ""); setReady(true); }, []);
  useEffect(() => {
    if (!token) return;
    let active = true;
    request<{ name: string | null }>("/auth/me", token).then(account => {
      if (!active) return;
      const first = account.name?.trim().split(/\s+/)[0] || "";
      setDisplayName(first);
      sessionStorage.setItem("twiggy_display_name", first);
    }).catch(() => { /* Keep the current greeting if the account endpoint is unavailable. */ });
    return () => { active = false; };
  }, [token]);
  const refreshCart = useCallback(async (auth: string) => { try { setCart(await request<Cart>("/cart", auth)); setCarts(await request<Cart[]>("/carts", auth)); } catch (e) { setNotice(e instanceof Error ? e.message : "Could not load cart."); } }, []);
  useEffect(() => {
    if (!token || !profile) return;
    let active = true;
    setSuggestions(null);
    request<Suggestions>("/suggestions", token).then(value => { if (active) setSuggestions(value); }).catch(() => {});
    return () => { active = false; };
  }, [token, profile]);
  const loadRestaurants = useCallback(async (auth: string) => { try { const result = await request<{ restaurants: Restaurant[] }>("/restaurants/search?max_price=100000", auth); setRestaurants(result.restaurants); } catch (e) { setNotice(e instanceof Error ? e.message : "Could not load restaurants."); } }, []);
  useEffect(() => { if (!token) return; let active = true; request<Profile>("/profile", token).then(p => { if (active) setProfile(p); }).catch(() => { if (active) setNotice("Could not load your profile. Please refresh the page to retry."); }); refreshCart(token); loadRestaurants(token); request<Order[]>("/orders", token).then(items => { if (active) { setOrderHistory(items); setTrackedIds(items.filter(item => !["DELIVERED", "CANCELLED"].includes(item.status)).map(item => item.order_id)); const latest = items[0]; if (latest) { setOrder(latest); setOrderId(latest.order_id); } } }).catch(() => {}); return () => { active = false; }; }, [token, refreshCart, loadRestaurants]);
  const activeOrderIds = orderHistory.filter(item => trackedIds.includes(item.order_id) && !["DELIVERED", "CANCELLED"].includes(item.status)).map(item => item.order_id).sort().join(",");
  useEffect(() => {
    if (!token || !activeOrderIds) return;
    const controller = new AbortController();
    for (const id of activeOrderIds.split(",")) {
      void (async () => {
        while (!controller.signal.aborted) {
          let terminal = false;
          try {
            await streamOrder(token, id, updated => {
              terminal = ["DELIVERED", "CANCELLED"].includes(updated.status);
              setOrderHistory(prev => prev.map(item => item.order_id === id ? updated : item));
              setOrder(prev => prev?.order_id === id ? updated : prev);
            }, controller.signal);
          } catch { /* Reconnect after a temporary connection failure. */ }
          if (terminal || controller.signal.aborted) return;
          await new Promise(resolve => setTimeout(resolve, 3000));
        }
      })();
    }
    return () => controller.abort();
  }, [token, activeOrderIds]);
  async function authDone(value: string, phone: string, name?: string) {
    let first = name?.trim().split(/\s+/)[0] || "";
    try {
      const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(phone.replace(/\D/g, "").slice(-10)));
      const key = "twiggy_name_" + Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
      if (first) localStorage.setItem(key, first);
      else first = localStorage.getItem(key) || "";
    } catch { /* Name storage is optional on insecure local origins. */ }
    sessionStorage.setItem("twiggy_token", value);
    sessionStorage.setItem("twiggy_display_name", first);
    setDisplayName(first); setToken(value); setAuthMode(null); setScreen("home");
  }
  function logout() { abort.current?.abort(); sessionStorage.removeItem("twiggy_token"); sessionStorage.removeItem("twiggy_display_name"); setDisplayName(""); sessionStorage.removeItem("twiggy_order_ids"); setToken(null); setProfile(null); setCart(null); setCarts([]); setMessages([]); setSessionId(null); setOrder(null); setOrderHistory([]); setTrackedIds([]); }
  async function selectRestaurantCart(id: string) { if (!token) return; try { setCart(await request<Cart>(`/carts/${id}/select`, token, { method: "POST" })); await refreshCart(token); } catch (e) { setNotice(e instanceof Error ? e.message : "Could not select cart."); } }
  async function updateCart(dishId: string, quantity: number) {
    if (!token) return false;
    try {
      setCart(await request<Cart>("/cart/items", token, { method: "POST", body: JSON.stringify({ dish_id: dishId, quantity, mode: "set" }) }));
      await refreshCart(token); return true;
    } catch (e) { setNotice(e instanceof Error ? e.message : "Could not update cart."); return false; }
  }
  async function openRestaurant(restaurant: Restaurant) { if (!token) return; setSelectedRestaurant(restaurant); setMenu(null); setScreen("restaurant"); try { setMenu(await request<Menu>(`/restaurants/${restaurant.id}/menu`, token)); } catch (e) { setNotice(e instanceof Error ? e.message : "Could not load menu."); } }
  async function addDish(dish: Dish) { if (!token) return; try { setCart(await request<Cart>("/cart/items", token, { method: "POST", body: JSON.stringify({ dish_id: dish.id, quantity: 1, mode: "add" }) })); await refreshCart(token); } catch (e) { setNotice(e instanceof Error ? e.message : "Could not add that dish."); } }
  async function send(message: string) { if (!token || !message.trim() || busy) return; if (screen === "chat" && pending && isOrderAgreement(message)) { setInput(""); setScreen("checkout"); return; } setInput(""); setBusy(true); setNotice(""); setMessages(prev => [...prev, { role: "user", text: message }, { role: "assistant", text: "", trace: [] }]); const controller = new AbortController(); let providerError = ""; let usedFallback = false; abort.current = controller; try { await streamChat(token, message, sessionId, event => { if (event.session_id) setSessionId(event.session_id); if (event.cart) setCart(event.cart); if (event.type === "tool_result" && event.name === "preview_order" && event.ok && event.result && typeof event.result === "object" && "summary" in event.result) setCheckoutPreview((event.result as { summary: Cart }).summary); if (event.type === "tool_result" && event.name === "place_order" && event.ok && event.result && typeof event.result === "object" && "order_id" in event.result) { const placed = event.result as Order; const ids = JSON.parse(sessionStorage.getItem("twiggy_order_ids") || "[]") as string[]; sessionStorage.setItem("twiggy_order_ids", JSON.stringify([...ids.filter(id => id !== placed.order_id), placed.order_id].slice(-10))); setOrder(placed); setTrackedIds(prev => [...new Set([...prev, placed.order_id])]); setOrderHistory(prev => [placed, ...prev.filter(item => item.order_id !== placed.order_id)].slice(0, 10)); setOrderId(placed.order_id); setCheckoutPreview(null); setScreen("orders"); } if (event.type === "done") { setPending(Boolean(event.pending_confirmation)); void refreshCart(token); } if (event.type === "provider_fallback") usedFallback = true; if (event.type === "error") { if (event.code === "MODEL_UNAVAILABLE") providerError = event.message || "The language model is temporarily unavailable."; else setNotice(event.message || "Chat could not complete."); } setMessages(prev => { const copy = [...prev]; const last = copy[copy.length - 1]; if (!last || last.role !== "assistant") return prev; if (event.type === "delta") copy[copy.length - 1] = { ...last, text: last.text + (event.text || "") }; if (["tool_call", "tool_result", "tool_rejected", "dish_cards"].includes(event.type)) copy[copy.length - 1] = { ...last, trace: [...(last.trace || []), event] }; return copy; }); }, controller.signal); if (providerError && !usedFallback) setNotice(providerError); } catch (e) { if (!controller.signal.aborted) setNotice(e instanceof Error ? e.message : "Chat failed."); } finally { if (abort.current === controller) { abort.current = null; setBusy(false); } } }
  async function track(id: string) { if (!token || !id.trim()) return; try { setOrder(await request<Order>(`/orders/${encodeURIComponent(id.trim())}`, token)); } catch (e) { setNotice(e instanceof Error ? e.message : "Order not found."); } }
  function startAnotherOrder() { setMessages([]); setCheckoutPreview(null); setPending(false); setInput(""); if (token) refreshCart(token); setScreen("chat"); }
  if (!ready) return <div className="loading-screen">Loading your table...</div>; if (!token) { if (authMode === null) return <Welcome onStart={mode => { setSignupPhone(""); setAuthMode(mode); }}/>; return <Auth key={String(authMode)} signup={authMode} initialPhone={signupPhone} onSignup={phone => { setSignupPhone(phone); setAuthMode(true); }} onAuth={authDone} onBack={() => setAuthMode(null)}/>; }
  const nav = (next: Screen) => { setScreen(next); };
  async function adjustChatQuantity(id: string, quantity: number) {
    if (busy) return;
    if (await updateCart(id, quantity)) {
      setPending(false); setCheckoutPreview(null);
      if (quantity > 0 || (cart?.items.length || 0) > 1) await send("preview my order");
      else await send("no");
    }
  }
  const beginCheckout = () => { if (busy) return; setCheckoutPreview(null); setPending(false); nav("checkout"); send("preview my order"); };
  return <div className="app-shell"><AppNav screen={screen} city={profile?.city} navigate={nav} logout={logout}/><main className="main-area"><header className="topbar"><div><p className="section-eyebrow">{screen === "home" ? "YOUR TABLE, YOUR RULES" : screen === "chat" ? "YOUR PERSONAL FOOD GENIE" : screen === "restaurants" ? "EXPLORE YOUR CITY" : screen === "restaurant" ? "SAFE MENU" : screen === "orders" ? "FOLLOW ALONG" : screen === "checkout" ? "SECURE CHECKOUT" : "MAKE IT YOURS"}</p><h1>{screen === "home" ? (displayName ? `Hello, ${displayName}.` : "Welcome back.") : screen === "chat" ? "Chat with Genie" : screen === "restaurants" ? "All restaurants" : screen === "restaurant" ? selectedRestaurant?.name : screen === "orders" ? "Your orders" : screen === "checkout" ? "Checkout" : "Your preferences"}</h1></div><div className="top-actions"><span className="desktop-city"><MapPin size={15}/> {profile?.city}</span><button className="cart-trigger" aria-label="Open cart" aria-haspopup="dialog" onClick={() => setCartSheet(true)}><ShoppingBag size={19}/><span>{cart?.items.reduce((count, item) => count + item.quantity, 0) || 0}</span></button><button className="avatar" aria-label="Open preferences" onClick={() => nav("profile")}><Settings2 size={17}/></button></div></header>{notice && <Toast onClose={() => setNotice("")}>{notice}</Toast>}
    {screen === "home" && <HomeView restaurants={restaurants} profile={profile} suggestions={suggestions} onChat={prompt => { nav("chat"); if (prompt) void send(prompt); }} onRestaurants={() => nav("restaurants")} onOpen={openRestaurant} onAdd={addDish} onProfile={() => nav("profile")} onOrders={() => nav("orders")}/>} {screen === "restaurants" && token && profile && <RestaurantDirectory token={token} city={profile.city}
      initial={restaurants} renderCard={r => <RestaurantCard restaurant={r} onOpen={() => openRestaurant(r)}/>}/>}
    {screen === "restaurant" && <MenuView key={selectedRestaurant?.id} menu={menu}
      cart={cart} onBack={() => nav("restaurants")} onAdd={addDish} onChange={updateCart}/>}
    {screen === "checkout" && <CheckoutView preview={checkoutPreview} cart={cart} pending={pending} busy={busy} onRetry={beginCheckout} onConfirm={() => send("yes")} onNo={() => send("no")} onBack={() => { nav("home"); setCartSheet(true); }}/>} {screen === "chat" && <ChatView trackedOrders={orderHistory.filter(item => trackedIds.includes(item.order_id))} messages={messages} input={input} setInput={setInput} send={send} busy={busy} pending={pending} onQuantity={adjustChatQuantity} onConfirm={() => nav("checkout")} onNo={() => send("no")} />}{screen === "orders" && <OrdersView order={order} history={orderHistory} orderId={orderId} setOrderId={setOrderId} track={track} onNewOrder={startAnotherOrder} onSelect={selected => { setOrder(selected); setOrderId(selected.order_id); }}/>} {screen === "profile" && profile && <ProfileView profile={profile} token={token} setProfile={setProfile} refreshCart={refreshCart} setNotice={setNotice} onLogout={logout}/>} </main>
    <Sheet open={cartSheet} onClose={() => setCartSheet(false)} title="Your cart"><CartPanel sessionId={screen === "chat" ? sessionId : null} cart={cart} carts={carts} onSelect={selectRestaurantCart} onChange={updateCart} onCheckout={() => { setCartSheet(false); beginCheckout(); }}/></Sheet>
  </div>;
}

function HomeView({ restaurants, profile, suggestions, onChat, onRestaurants, onOpen, onAdd, onProfile, onOrders }: {
  restaurants: Restaurant[]; profile: Profile | null; onChat: (prompt?: string) => void;
  suggestions: Suggestions | null;
  onRestaurants: () => void; onOpen: (r: Restaurant) => void; onAdd: (d: Dish) => void; onProfile: () => void; onOrders: () => void;
}) {
  const popular = restaurants.flatMap(r => (r.dishes || []).map(d => ({ dish: d, restaurant: r })))
    .filter(({ dish }) => dish.price <= (profile?.budget || 500)).slice(0, 4);
  const moods = [
    { title: "Fresh & veggie", prompt: "Find me something vegetarian", theme: "south" as const },
    { title: "Comfort food", prompt: "Suggest a comforting meal", theme: "north" as const },
    { title: "Bring the heat", prompt: "Find me a spicy meal", theme: "chinese" as const },
    { title: "Sweet tooth", prompt: "Find me a safe dessert", theme: "dessert" as const },
  ];
  return <div className="discover-layout"><section className="content home-content">
    <div className="home-hero">
      <div className="hero-copy"><span className="hero-kicker">YOUR PERSONAL FOOD GENIE</span>
        <h2>What are we<br/><em>feeling today?</em></h2>
        <p>Discover meals that fit your taste, budget and food preferences.</p>
        <button className="button orange" onClick={() => onChat()}><Sparkles size={17}/> Ask Genie <ArrowRight size={16}/></button>
      </div>
      <div className="hero-illustration"><FoodIllustration className="hero-plate"/></div>
    </div>
    <div className="constraint-row" aria-label="Active food preferences">
      <span className="constraint-label">Your preferences</span>
      <span className="constraint-pill"><Leaf size={14}/> {label(profile?.diet || "veg")}</span>
      <span className="constraint-pill">{profile?.allergens.length ? `${profile.allergens.length} allergen exclusions` : "No allergen exclusions"}</span>
      <span className="constraint-pill">Budget {money(profile?.budget || 500)}</span>
      <button className="text-button" onClick={onProfile}>Edit</button>
    </div>
    {suggestions && suggestions.suggestions.length > 0 && <>
      <div className="section-row"><div><p className="section-eyebrow">RIGHT NOW</p><h2>Suggestions for you</h2></div></div>
      <div className="popular-grid">{suggestions.suggestions.map(({ dish, restaurant_name, reason }, index) =>
        <div className={`popular-card suggestion-card suggestion-tone-${index % 6}`} key={dish.id}>
          <div className="suggestion-art"><CuisineArt theme={cuisineTheme(dish.name)}/><span>Safe pick</span></div>
          <div className="popular-info"><small>{restaurant_name}</small>
          <h3>{dish.name}</h3><span>{reason} · {money(dish.price)}</span>
          <button className="add-dish" onClick={() => onAdd(dish)}>Add <Plus size={15}/></button>
        </div></div>)}</div>
    </>}
    <div className="section-row"><div><p className="section-eyebrow">EXPLORE BY MOOD</p><h2>Find your flavour</h2></div></div>
    <div className="category-grid">{moods.map(mood =>
      <button key={mood.title} className={`category-card mood-${mood.theme}`} onClick={() => onChat(mood.prompt)}>
        <CuisineArt theme={mood.theme} className="mood-art"/><b>{mood.title}</b><span>Explore <ArrowRight size={13}/></span>
      </button>)}</div>
    <div className="section-row"><div><p className="section-eyebrow">SAFE PICKS</p><h2>Popular near you</h2></div></div>
    <div className="popular-grid">{popular.length ? popular.map(({ dish, restaurant }) =>
      <div className="popular-card" key={dish.id}>
        <div className={`popular-art tone-art-${avatarTone(restaurant.name)}`}><CuisineArt theme={cuisineTheme(restaurant.cuisine)}/></div>
        <div className="popular-info"><small>{restaurant.name}</small><h3>{dish.name}</h3>
          <span>{money(dish.price)} · {Math.ceil(dish.eta_minutes)} min</span>
          <button className="add-dish" onClick={() => onAdd(dish)} aria-label={`Add ${dish.name} to cart`}>Add <Plus size={15}/></button>
        </div>
      </div>) : <EmptyState icon={<Store size={24}/>} title="No matching picks yet">Try updating your preferences.</EmptyState>}</div>
    <div className="section-row"><div><p className="section-eyebrow">IN YOUR CITY</p><h2>Restaurants to try</h2></div>
      <button className="text-button" onClick={onRestaurants}>View all <ArrowRight size={15}/></button></div>
    <div className="restaurant-grid compact">{restaurants.slice(0, 3).map(r =>
      <RestaurantCard key={r.id} restaurant={r} onOpen={() => onOpen(r)}/>)}</div>
  </section>
    <aside className="discover-rail" aria-label="Discover shortcuts">
      <div className="discover-rail-card local-card">
        <span className="rail-icon"><MapPin size={20}/></span>
        <p className="section-eyebrow">YOUR CITY</p><h2>{profile?.city || "Your city"}</h2>
        <p>{suggestions?.period ? `${label(suggestions.period)} picks` : "Explore food near you"}{suggestions?.weather ? ` · ${label(suggestions.weather)}` : ""}</p>
        <button className="text-button" onClick={onProfile}>Edit preferences <ArrowRight size={15}/></button>
      </div>
      <div className="discover-rail-card"><span className="rail-icon"><Sparkles size={20}/></span>
        <p className="section-eyebrow">QUICK ACTIONS</p><h2>Ask Genie</h2>
        <div className="rail-actions">{[
          ["Surprise me", "Suggest something"],
          ["Meals under budget", `Show me meals under ${profile?.budget || 500}`],
        ].map(([title, prompt]) => <button key={title} onClick={() => onChat(prompt)}>{title}<ArrowRight size={15}/></button>)}
          <button onClick={onOrders}>View my orders <ArrowRight size={15}/></button></div>
      </div>
      <button className="rail-restaurants" onClick={onRestaurants}><Store size={19}/><span>Browse all restaurants</span><ArrowRight size={15}/></button>
    </aside>
  </div>;
}

function CheckoutView({ preview, cart, pending, busy, onConfirm, onNo, onBack, onRetry }: { preview: Cart | null; cart: Cart | null; pending: boolean; busy: boolean; onConfirm: () => void; onNo: () => void; onBack: () => void; onRetry: () => void }) { const [demoReady, setDemoReady] = useState(false); const summary = preview || cart; return <section className="checkout-page"><button className="back-link" onClick={onBack}><ArrowLeft size={15}/> Back to cart</button><div className="checkout-card"><div className="section-eyebrow">SECURE CHECKOUT</div><h2>Review your order</h2><p className="checkout-sub">Everything is checked against your Genie preferences before placement.</p>{summary ? <><div className="checkout-restaurant"><Store size={16}/> {summary.restaurant_name}</div><div className="checkout-items">{summary.items.map(item => <div key={item.dish_id}><span>{item.quantity} × {item.name}</span><b>{money(item.subtotal)}</b></div>)}</div><div className="checkout-total"><span>Total</span><strong>{money(summary.total)}</strong></div>{summary.eta_minutes !== null && <div className="eta"><Clock3 size={15}/> Estimated delivery <b>{Math.ceil(summary.eta_minutes)} min</b></div>}</> : <div className="checkout-loading">Preparing your safety-checked preview...</div>}{pending && summary && <DemoPayment ready={demoReady} onReady={setDemoReady}/>}{summary?.warning && <p className="checkout-high-value" role="note">{summary.warning}</p>}{pending && summary && summary.total > 2000 && <p className="checkout-high-value" role="note">High-value order · Orders above ₹2,000 require a second confirmation.</p>}{pending && <div className="checkout-confirm" role="group" aria-label="Confirm your order"><div className="checkout-confirm-heading"><span className="checkout-confirm-icon"><Check size={20}/></span><div><b>Ready to place your order?</b><span>Review the items and total above, then make your choice.</span></div></div><div className="checkout-confirm-actions"><button type="button" className="confirm-yes" onClick={onConfirm} disabled={busy || !demoReady || !summary}>Yes, place order <ArrowRight size={16}/></button><button type="button" className="confirm-no" onClick={onNo} disabled={busy}>Keep editing</button></div><p>We will only place it after you confirm.</p></div>}{busy && !pending && <p className="checkout-loading">Checking the cart…</p>}{!busy && !pending && summary && <div className="checkout-confirm"><p>We couldn’t prepare a confirmation. Review the cart or try the safety check again.</p><button type="button" className="confirm-yes" onClick={onRetry}>Retry checkout <ArrowRight size={16}/></button></div>}</div></section>; }
const toolLabels: Record<string, string> = {
  search_restaurants: "Search restaurants", get_menu: "Read menu", add_to_cart: "Update cart",
  view_cart: "Review cart", preview_order: "Prepare preview", place_order: "Place order",
  track_order: "Track order", cancel_order: "Cancel order",
};

function ToolTrace({ trace }: { trace: StreamEvent[] }) {
  const calls = trace.filter(e => e.type === "tool_call" || e.type === "tool_rejected");
  if (!calls.length) return null;
  return <details className="trace">
    <summary><ChevronDown size={15}/> Activity <span>{calls.length} steps</span></summary>
    {calls.map((event, i) => {
      const result = trace.slice(trace.indexOf(event) + 1).find(e => e.type === "tool_result" && e.name === event.name);
      const failed = event.type === "tool_rejected" || result?.ok === false;
      return <div className="trace-item" key={i}><i className={failed ? "trace-error" : "trace-ok"}/>
        <span>{toolLabels[event.name || ""] || "Tool activity"}</span><small>{failed ? "Blocked" : result ? "Done" : "Working"}</small></div>;
    })}
  </details>;
}

function ChatView({ trackedOrders, messages, input, setInput, send, busy, pending, onConfirm, onNo, onQuantity }: {
  trackedOrders: Order[]; messages: Message[]; input: string; setInput: (s: string) => void;
  send: (s: string) => void; busy: boolean; pending: boolean; onConfirm: () => void; onNo: () => void;
  onQuantity: (id: string, quantity: number) => void;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const replyIndex = messages.reduce((last, message, index) => message.role === "assistant" && message.text ? index : last, -1);
  useEffect(() => {
    const el = scrollRef.current;
    if (el && follow.current) el.scrollTop = el.scrollHeight;
  }, [messages, pending, busy, trackedOrders]);
  return <section className="chat-layout">
    <div className="chat-column">
      <div className="chat-scroll" ref={scrollRef} onScroll={e => {
        const el = e.currentTarget; follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 72;
      }}>
        {!messages.length && <div className="chat-empty">
          <div className="genie-mark"><Sparkles size={26}/></div><p className="section-eyebrow">GENIE IS LISTENING</p>
          <h2>What’s on your mind?</h2><p>Ask for a dish, a mood, or a meal that fits your preferences.</p>
          <div className="prompt-row"><button onClick={() => send("Something vegetarian under ₹300")}>Something veggie <Leaf size={15}/></button>
            <button onClick={() => send("Find me a comforting dinner")}>Comfort food <Utensils size={15}/></button></div>
        </div>}
        <div className="messages">{messages.map((m, i) => <div className={`message-row ${m.role}`} key={i}>
          {m.role === "assistant" && <div className="message-icon"><Sparkles size={16}/></div>}
          <div className="message-content">
            {m.role === "assistant" && <span className="message-label">GENIE</span>}
            {m.role === "assistant" ? <>
              {m.text ? <ChatReply text={m.text} trace={m.trace} interactive={i === messages.length - 1 && !busy}
                onSelect={id => send(`Add dish ${id}`)} onQuantity={pending ? onQuantity : undefined}/> :
                busy && i === messages.length - 1 ? <div className="typing-indicator" role="status" aria-label="Genie is thinking"><i/><i/><i/></div> : null}
              {!!m.trace?.length && <ToolTrace trace={m.trace}/>}
            </> : <div className="bubble">{m.text}</div>}
          </div>
        </div>)}</div>
        {pending && <div className="confirm-card"><div><b>Ready to place this order?</b><span>Review your order and choose a payment method before confirming.</span></div>
          <div><button className="confirm-yes" disabled={busy} onClick={onConfirm}>Review & choose payment</button>
            <button className="confirm-no" disabled={busy} onClick={onNo}>No, not yet</button></div></div>}
        {trackedOrders.map(item => <div className="chat-tracking" key={item.order_id} aria-live="polite">
          <span className="section-eyebrow">{["DELIVERED", "CANCELLED"].includes(item.status) ? "ORDER UPDATE" : "LIVE ORDER"}</span>
          <b>Order #{item.order_id.slice(0, 8)}</b><span>{item.status.replaceAll("_", " ").toLowerCase()}</span>
        </div>)}
      </div>
      <VoiceControls input={input} setInput={setInput} busy={busy}
        reply={replyIndex >= 0 ? messages[replyIndex].text : ""} replyIndex={replyIndex}/>
      <form className="composer" onSubmit={e => { e.preventDefault(); send(input); }}>
        <input aria-label="Message Genie" value={input} onChange={e => setInput(e.target.value)} disabled={busy}
          placeholder="Ask Genie anything about food…"/>
        <button aria-label="Send message" disabled={busy || !input.trim()}><Send size={17}/></button>
      </form>
    </div>
  </section>;
}

function OrdersView({ order, history, orderId, setOrderId, track, onNewOrder, onSelect }: { order: Order | null; history: Order[]; orderId: string; setOrderId: (s: string) => void; track: (s: string) => void; onNewOrder: () => void; onSelect: (order: Order) => void }) {
  const stages = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
  const current = order ? stages.indexOf(order.status) : -1;
  return <section className="content narrow">
    <div className="page-intro"><p className="section-eyebrow">FOLLOW ALONG</p><h2>Your order journey</h2><p>Your latest 10 orders stay here, so you can track them anytime.</p></div>
    <form className="order-search" onSubmit={e => { e.preventDefault(); track(orderId); }}><input value={orderId} onChange={e => setOrderId(e.target.value)} placeholder="Order ID" aria-label="Order ID" required/><button className="button orange">Track <ArrowRight size={16}/></button></form>
    {order ? <div className="order-surface"><div className="order-head"><div><span className="status-pill">{label(order.status)}</span><h3>Order #{order.order_id.slice(0, 8)}</h3></div><b>{money(order.total)}</b></div>{order.status === "CANCELLED" ? <p className="order-cancelled">This order was cancelled.</p> : <Stepper steps={stages.map(label)} current={current}/>}<div className="order-lines">{order.items.map(item => <div key={item.dish_id}><span>{item.quantity} × {item.name}</span><b>{money(item.subtotal)}</b></div>)}</div><button className="button orange" onClick={onNewOrder}>Order something else <ArrowRight size={16}/></button></div> : <div className="order-placeholder"><ShoppingBag size={28}/><p>Your tracking card will appear here.</p><button className="button orange" onClick={onNewOrder}>Start an order <ArrowRight size={16}/></button></div>}
    {history.length > 0 && <div className="history-section"><div className="menu-heading"><div><p className="section-eyebrow">ORDER HISTORY</p><h2>Past orders</h2></div><span>{history.length} recent</span></div><div className="history-list">{history.map(item => <button type="button" className={item.order_id === order?.order_id ? "history-card selected" : "history-card"} key={item.order_id} onClick={() => onSelect(item)} aria-label={`View order ${item.order_id}`} aria-current={item.order_id === order?.order_id ? "true" : undefined}>
      <span className="history-card-icon"><ShoppingBag size={22}/></span>
      <span className="history-card-main"><span className="history-card-top"><span className="history-card-title">{item.items.map(line => `${line.quantity}× ${line.name}`).join(", ")}</span><span className={`history-status ${item.status === "CANCELLED" ? "cancelled" : item.status === "DELIVERED" ? "delivered" : "active"}`}>{label(item.status)}</span></span><span className="history-card-meta">{new Date(item.placed_at * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })} <span aria-hidden="true">·</span> {item.items.reduce((sum, line) => sum + line.quantity, 0)} items <span aria-hidden="true">·</span> #{item.order_id.slice(0, 8)}</span></span>
      <span className="history-card-end"><strong>{money(item.total)}</strong><span>View details <ArrowRight size={14}/></span></span>
    </button>)}</div></div>}
  </section>;
}
function ProfileView({ profile, token, setProfile, refreshCart, setNotice, onLogout }: { onLogout: () => void; profile: Profile; token: string; setProfile: (p: Profile) => void; refreshCart: (t: string) => void; setNotice: (s: string) => void }) { const [locating, setLocating] = useState(false); const [locationError, setLocationError] = useState(""); return <section className="content narrow"><div className="page-intro"><p className="section-eyebrow">MAKE IT YOURS</p><h2>Food rules & address</h2><p>Genie uses these on every safe suggestion.</p></div><div className="profile-surface"><PreferenceStep profile={profile} setProfile={setProfile}/><AddressStep profile={profile} setProfile={setProfile} locate={() => locateAddress(profile, setProfile, setLocationError, setLocating)} locating={locating}/>{locationError && <p className="error" role="alert">{locationError}</p>}<button className="button orange" onClick={async () => { try { const updated = await request<Profile>("/profile", token, { method: "PUT", body: JSON.stringify(profile) }); setProfile(updated); await refreshCart(token); setNotice("Preferences saved."); } catch (e) { setNotice(e instanceof Error ? e.message : "Could not save preferences."); } }}>Save preferences <Check size={16}/></button><div className="profile-signout"><button type="button" className="button secondary" onClick={onLogout}><LogOut size={16}/> Sign out</button></div></div></section>; }
