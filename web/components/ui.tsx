"use client";

import { useEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { ArrowRight, Check, Compass, LogOut, MapPin, MessageCircle, Settings2, ShoppingBag, Sparkles, Store, X } from "lucide-react";

export function Button({ className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" className={`ui-button ${className}`} {...props}/>;
}
export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`ui-card ${className}`}>{children}</div>;
}
export function Chip({ selected, className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { selected?: boolean }) {
  return <Button className={`ui-chip ${selected ? "is-selected" : ""} ${className}`} aria-pressed={!!selected} {...props}/>;
}
export function Badge({ children, tone = "info" }: { children: ReactNode; tone?: "success" | "warning" | "danger" | "info" }) {
  return <span className={`ui-badge tone-${tone}`}>{children}</span>;
}
export function Skeleton({ className = "" }: { className?: string }) {
  return <span aria-hidden="true" className={`skeleton ${className}`}/>;
}
export function Sheet({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);
  return <dialog ref={ref} className="ui-sheet" aria-label={title} onClose={onClose} onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
    <div className="sheet-head"><h2>{title}</h2><Button className="icon-button" onClick={onClose} aria-label="Close sheet"><X size={20}/></Button></div>
    {children}
  </dialog>;
}
export function Toast({ children, onClose }: { children: ReactNode; onClose: () => void }) {
  return <div className="ui-toast" role="status"><span>{children}</span><Button className="icon-button" onClick={onClose} aria-label="Dismiss notification"><X size={16}/></Button></div>;
}
export function EmptyState({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return <div className="ui-empty"><span className="empty-icon">{icon}</span><h3>{title}</h3><p>{children}</p></div>;
}
export function Stepper({ steps, current }: { steps: string[]; current: number }) {
  return <ol className="ui-stepper">{steps.map((step, i) => <li key={step} className={i <= current ? "reached" : ""} aria-current={i === current ? "step" : undefined}>
    <span>{i < current ? <Check size={15}/> : i + 1}</span><small>{step}</small>
  </li>)}</ol>;
}

type Navigation = "home" | "chat" | "restaurants" | "orders" | "profile";
export function AppNav({ screen, city, navigate, logout }: { screen: string; city?: string; navigate: (screen: Navigation) => void; logout: () => void }) {
  const links = [
    { id: "home", label: "Discover", icon: Compass },
    { id: "chat", label: "Genie chat", icon: MessageCircle },
    { id: "restaurants", label: "Restaurants", icon: Store },
    { id: "orders", label: "Orders", icon: ShoppingBag },
    { id: "profile", label: "Preferences", icon: Settings2 },
  ] as const;
  return <aside className="sidebar">
    <button className="brand" onClick={() => navigate("home")}><span><Sparkles size={20}/></span>twiggy<strong>genie</strong></button>
    <div className="city-pill"><MapPin size={15}/>{city || "Your city"}</div>
    <nav aria-label="Main navigation">{links.map(({ id, label, icon: Icon }) => {
      const active = screen === id || (id === "restaurants" && screen === "restaurant");
      return <button key={id} className={`nav-item ${active ? "active" : ""}`} aria-current={active ? "page" : undefined} onClick={() => navigate(id)}><Icon size={19}/><span>{label}</span></button>;
    })}</nav>
    <div className="sidebar-bottom"><button className="nav-item logout" onClick={logout}><LogOut size={18}/><span>Sign out</span><ArrowRight size={14}/></button></div>
  </aside>;
}
