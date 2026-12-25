import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowRight, Minus, Plus, ShieldCheck } from "lucide-react";
import { Cart, StreamEvent } from "./api";

type DishCard = {
  id: string; name: string; restaurant_name: string; price: number;
  spice_level: number; eta_minutes: number;
};

function previewFrom(trace: StreamEvent[]): Cart | null {
  const event = [...trace].reverse().find(item => item.type === "tool_result" && item.name === "preview_order" && item.ok);
  if (!event?.result || typeof event.result !== "object" || !("summary" in event.result)) return null;
  return (event.result as { summary: Cart }).summary;
}

export default function ChatReply({ text, trace = [], onSelect, onQuantity, interactive = false }: {
  text: string; trace?: StreamEvent[]; onSelect: (id: string) => void;
  onQuantity?: (id: string, quantity: number) => void; interactive?: boolean;
}) {
  const preview = previewFrom(trace);
  const cards = trace.find(event => event.type === "dish_cards")?.result as DishCard[] | undefined;
  return <div className="chat-reply">
    <div className="bubble"><ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown></div>
    {preview && <div className="chat-preview-card">
      <b><ShieldCheck size={16}/> {preview.restaurant_name}</b>
      {preview.items.map(item => <div className="preview-line" key={item.dish_id}><span>{item.quantity} × {item.name}</span><strong>₹{item.subtotal}</strong>
        {interactive && onQuantity && <div className="qty mini">
          <button aria-label={`Remove one ${item.name}`} onClick={() => onQuantity(item.dish_id, item.quantity - 1)}><Minus size={13}/></button>
          <b>{item.quantity}</b>
          <button aria-label={`Add one ${item.name}`} disabled={item.quantity >= 20} onClick={() => onQuantity(item.dish_id, item.quantity + 1)}><Plus size={13}/></button>
        </div>}
      </div>)}
      <div className="chat-preview-total"><span>Total · {preview.eta_minutes === null ? "ETA unavailable" : `${Math.ceil(preview.eta_minutes)} min ETA`}</span><strong>₹{preview.total}</strong></div>
      {preview.warning && <p>{preview.warning}</p>}
      {preview.total > 2000 && <p className="high-value-note">Orders above ₹2,000 require two separate confirmations.</p>}
    </div>}
    {!preview && Array.isArray(cards) && <div className="chat-dish-grid">{cards.map(choice =>
      <div className="chat-dish-card" key={choice.id}>
        <small>{choice.restaurant_name}</small><b>{choice.name}</b>
        <span>₹{choice.price} · spice {choice.spice_level}/5 · {Math.ceil(choice.eta_minutes)} min</span>
        <small>Dish ID: {choice.id}</small>
        {interactive && <button className="chat-select" onClick={() => onSelect(choice.id)}>Choose dish <ArrowRight size={14}/></button>}
      </div>
    )}</div>}
  </div>;
}
