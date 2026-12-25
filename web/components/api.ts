export type Profile = {
  city: string; lat: number; lng: number; diet: string; allergens: string[]; budget: number;
};

export class ApiError extends Error {
  constructor(message: string, public code?: string) { super(message); }
}
export type Cart = {
  restaurant_id: string | null; restaurant_name: string | null; items: { dish_id: string; name: string; quantity: number;
  price: number; subtotal: number; spice_level: number; blocked_reason: string | null }[];
  total: number; eta_minutes: number | null; warning: string | null;
};
export type Dish = {
  id: string; name: string; veg_type: string; jain_friendly: boolean; spice_level: number;
  allergens: string[]; price: number; prep_minutes: number; rating: number; eta_minutes: number;
};
export type Restaurant = {
  id: string; name: string; city: string; cuisine: string; rating: number;
  open_hours: string; is_open: boolean; price_band: number; dishes?: Dish[];
};
export type Menu = { restaurant: Restaurant; dishes: Dish[]; blocked: { id: string; name: string; reason: string }[] };
export type Suggestions = { period: string; weather: string | null; suggestions: {
  dish: Dish; restaurant_id: string; restaurant_name: string; reason: string;
}[] };
export type Order = {
  order_id: string; status: string; total: number; placed_at: number;
  items: { dish_id: string; name: string; quantity: number; subtotal: number }[];
  events: { status: string; timestamp: number }[];
};
export type StreamEvent = {
  type: string; session_id?: string; name?: string; arguments?: unknown; result?: unknown;
  ok?: boolean; cart?: Cart | null; text?: string; message?: string; code?: string;
  pending_confirmation?: boolean;
};

export async function request<T>(path: string, token?: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const fetchOnce = () => fetch(`/api${path}`, { ...init, headers, cache: "no-store" });
  let response = await fetchOnce();
  if ((init?.method || "GET").toUpperCase() === "GET" &&
      [500, 502, 503, 504].includes(response.status)) {
    await new Promise(resolve => setTimeout(resolve, 350));
    response = await fetchOnce();
  }
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new ApiError(detail?.message || `Request failed (${response.status})`, detail?.code);
  }
  return response.json() as Promise<T>;
}

export async function streamChat(token: string, message: string, sessionId: string | null,
  onEvent: (event: StreamEvent) => void, signal: AbortSignal) {
  const response = await fetch("/api/chat", {
    method: "POST", signal,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ message, ...(sessionId ? { session_id: sessionId } : {}) }),
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(detail?.message || `Chat failed (${response.status})`);
  }
  if (!response.body) throw new Error("The chat stream is unavailable.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;
  const process = (block: string) => {
    const data = block.split(/\r?\n/).filter(line => line.startsWith("data:"))
      .map(line => line.slice(5).trimStart()).join("\n");
    if (!data) return;
    const event = JSON.parse(data) as StreamEvent;
    if (event.type === "done") completed = true;
    onEvent(event);
  };
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() || "";
      blocks.forEach(process);
      if (done) break;
    }
    if (buffer.trim()) process(buffer);
    if (!completed) throw new Error("The chat stream ended early. Check your cart before trying again.");
  } finally { reader.releaseLock(); }
}

export async function streamOrder(token: string, id: string, onOrder: (order: Order) => void,
  signal: AbortSignal) {
  const response = await fetch(`/api/orders/${encodeURIComponent(id)}/events`, {
    headers: { Authorization: `Bearer ${token}` }, signal, cache: "no-store"
  });
  if (!response.ok || !response.body) throw new Error("Order tracking is unavailable.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() || "";
      for (const block of blocks) {
        const data = block.split(/\r?\n/).find(line => line.startsWith("data:"));
        if (data) onOrder(JSON.parse(data.slice(5).trim()) as Order);
      }
      if (done) return;
    }
  } finally { reader.releaseLock(); }
}
