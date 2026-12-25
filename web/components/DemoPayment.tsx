"use client";

import { useEffect, useState } from "react";
import { Banknote, CreditCard, Smartphone, Check } from "lucide-react";

const methods = [
  { id: "cash", title: "Cash on delivery", detail: "Pay when your order arrives", icon: Banknote },
  { id: "card", title: "Card", detail: "Simulated debit or credit card", icon: CreditCard },
  { id: "upi", title: "UPI", detail: "Simulated UPI payment", icon: Smartphone },
] as const;

export default function DemoPayment({ ready, onReady }: { ready: boolean; onReady: (value: boolean) => void }) {
  const [selected, setSelected] = useState<(typeof methods)[number]["id"]>("cash");
  useEffect(() => { onReady(true); }, [onReady]);
  return <fieldset className="demo-payment">
    <legend>Payment method <span>Demo</span></legend>
    <p>Choose a demo method. No money is charged and no payment details are collected.</p>
    <div className="demo-payment-options">
      {methods.map(({ id, title, detail, icon: Icon }) =>
        <label key={id} className={selected === id ? "selected" : ""}>
          <input type="radio" name="demo-payment" value={id} checked={selected === id}
            onChange={() => { setSelected(id); onReady(id === "cash"); }}/>
          <Icon size={21} aria-hidden="true"/>
          <span><b>{title}</b><small>{detail}</small></span>
          {selected === id && <Check size={17} aria-hidden="true"/>}
        </label>)}
    </div>
    {selected !== "cash" && <button type="button" className="demo-payment-action" disabled={ready}
      onClick={() => onReady(true)}>{ready ? "Demo payment simulated" : `Simulate ${selected === "card" ? "card" : "UPI"} payment`}</button>}
    {ready && <p role="status">{selected === "cash" ? "Cash on delivery selected." : "Simulation complete. No money was charged."}</p>}
  </fieldset>;
}
