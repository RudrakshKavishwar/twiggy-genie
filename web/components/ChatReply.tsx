import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { Cart, StreamEvent } from "./api";

type DishChoice = { restaurant: string; dish: string; price: string; spice: string; eta: string };

function splitDishTable(text: string): { intro: string; choices: DishChoice[]; outro: string } | null {
  const lines = text.split("\n");
  const tableStart = lines.findIndex(line => /^\s*\|.*\|\s*$/.test(line));
  if (tableStart < 0 || !lines[tableStart + 1]?.match(/^\s*\|[\s|:\-]+\|\s*$/)) return null;
  const cells = (line: string) => line.trim().replace(/^\||\|$/g, "").split("|").map(cell => cell.trim());
  const headers = cells(lines[tableStart]).map(cell => cell.toLowerCase());
  const column = (name: string) => headers.findIndex(header => header.includes(name));
  const restaurantAt = column("restaurant");
  const dishAt = column("dish");
  const priceAt = column("price");
  if (restaurantAt < 0 || dishAt < 0 || priceAt < 0) return null;
  const spiceAt = column("spice");
  const etaAt = column("eta");
  const choices: DishChoice[] = [];
  let end = tableStart + 2;
  while (end < lines.length && /^\s*\|.*\|\s*$/.test(lines[end])) {
    const row = cells(lines[end]);
    if (row[restaurantAt] && row[dishAt]) choices.push({
      restaurant: row[restaurantAt].replaceAll("**", ""),
      dish: row[dishAt].replaceAll("**", ""),
      price: row[priceAt], spice: spiceAt >= 0 ? row[spiceAt] : "",
      eta: etaAt >= 0 ? row[etaAt] : "",
    });
    end += 1;
  }
  return choices.length ? {
    intro: lines.slice(0, tableStart).join("\n").trim(),
    choices, outro: lines.slice(end).join("\n").trim(),
  } : null;
}

function previewFrom(trace: StreamEvent[]): Cart | null {
  const event = [...trace].reverse().find(item => item.type === "tool_result" && item.name === "preview_order" && item.ok);
  if (!event?.result || typeof event.result !== "object" || !("summary" in event.result)) return null;
  return (event.result as { summary: Cart }).summary;
}

export default function ChatReply({ text, trace = [] }: { text: string; trace?: StreamEvent[] }) {
  const preview = previewFrom(trace);
  if (preview) {
    const question = text.split(/\n\s*\n/).at(-1)?.trim() || "Confirm this order?";
    return <div className="chat-reply">
      <div className="bubble"><ReactMarkdown remarkPlugins={[remarkGfm]}>{question}</ReactMarkdown></div>
      <div className="chat-preview-card">
        <b>{preview.restaurant_name}</b>
        {preview.items.map(item => <div key={item.dish_id}><span>{item.quantity} × {item.name}</span><strong>₹{item.subtotal}</strong></div>)}
        <div className="chat-preview-total"><span>Total · {preview.eta_minutes === null ? "ETA unavailable" : `${Math.ceil(preview.eta_minutes)} min ETA`}</span><strong>₹{preview.total}</strong></div>
        {preview.warning && <p>{preview.warning}</p>}
      </div>
    </div>;
  }
  const table = splitDishTable(text);
  if (table) return <div className="chat-reply">
    {table.intro && <div className="bubble"><ReactMarkdown remarkPlugins={[remarkGfm]}>{table.intro}</ReactMarkdown></div>}
    <div className="chat-dish-grid">{table.choices.map((choice, index) => <div className="chat-dish-card" key={`${choice.restaurant}-${choice.dish}-${index}`}>
      <small>{choice.restaurant}</small><b>{choice.dish}</b>
      <span>₹{choice.price}{choice.spice && ` · spice ${choice.spice}/5`}{choice.eta && ` · ${choice.eta} min`}</span>
    </div>)}</div>
    {table.outro && <div className="bubble"><ReactMarkdown remarkPlugins={[remarkGfm]}>{table.outro}</ReactMarkdown></div>}
  </div>;
  return <div className="bubble"><ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown></div>;
}
