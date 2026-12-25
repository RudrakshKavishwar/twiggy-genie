"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowLeft, ArrowRight, Leaf, Search, Store } from "lucide-react";
import { request, type Restaurant } from "./api";
import closedDirectory from "./closed-restaurants.json";
import { Chip, EmptyState, Skeleton } from "./ui";

type Props = { token: string; city: string; initial: Restaurant[]; renderCard: (r: Restaurant) => ReactNode };

export default function RestaurantDirectory({ token, city, initial, renderCard }: Props) {
  const [rows, setRows] = useState(initial);
  const [query, setQuery] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [veg, setVeg] = useState(false);
  const [rating, setRating] = useState("");
  const [eta, setEta] = useState("");
  const [price, setPrice] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  // Search omits closed restaurants. The seed directory supplies their display-only metadata.
  const closed = useMemo(() => closedDirectory.filter(r => r.city === city), [city]);
  const cuisines = useMemo(() => [...new Set([...initial, ...closed].map(r => r.cuisine))].sort(), [initial, closed]);

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ max_price: price || "100000" });
    if (cuisine) params.set("cuisine", cuisine);
    if (veg) params.set("veg", "true");
    if (rating) params.set("min_rating", rating);
    if (eta) params.set("max_eta_minutes", eta);
    const timer = setTimeout(() => {
      setLoading(true); setError("");
      request<{ restaurants: Restaurant[] }>(`/restaurants/search?${params}`, token, { signal: controller.signal })
        .then(data => setRows(data.restaurants))
        .catch(() => { if (!controller.signal.aborted) setError("Could not refresh restaurants. Please try again."); })
        .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    }, 180);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [token, cuisine, veg, rating, eta, price]);

  const results = useMemo(() => {
    const extra = closed.filter(r => !rows.some(row => row.id === r.id) && !veg && !eta && !price
      && (!cuisine || r.cuisine === cuisine) && (!rating || r.rating >= Number(rating)));
    const needle = query.trim().toLowerCase();
    return [...rows, ...extra].filter(r => `${r.name} ${r.cuisine}`.toLowerCase().includes(needle));
  }, [rows, closed, query, cuisine, veg, rating, eta, price]);
  const pages = Math.max(1, Math.ceil(results.length / 8));
  const current = Math.min(page, pages);
  const resetPage = () => setPage(1);
  const clear = () => { setQuery(""); setCuisine(""); setVeg(false); setRating(""); setEta(""); setPrice(""); resetPage(); };
  return <section className="content directory-view">
    <div className="section-intro"><p className="section-eyebrow">RESTAURANT DIRECTORY</p>
      <h2>Explore {city}</h2><p>Browse restaurants and find food that fits your preferences.</p></div>
    <div className="directory-controls">
      <label className="directory-search"><Search size={18}/><input value={query} placeholder="Search restaurants or cuisine"
        onChange={e => { setQuery(e.target.value); resetPage(); }}/></label>
      <div className="filter-row" aria-label="Restaurant filters">
        <label className="filter-pill">Cuisine<select value={cuisine} onChange={e => { setCuisine(e.target.value); resetPage(); }}>
          <option value="">All</option>{cuisines.map(c => <option key={c}>{c}</option>)}</select></label>
        <Chip selected={veg} onClick={() => { setVeg(!veg); resetPage(); }}><Leaf size={15}/> Veg</Chip>
        <label className="filter-pill">Rating<select value={rating} onChange={e => { setRating(e.target.value); resetPage(); }}>
          <option value="">Any</option><option value="4">4+</option><option value="4.5">4.5+</option></select></label>
        <label className="filter-pill">ETA<select value={eta} onChange={e => { setEta(e.target.value); resetPage(); }}>
          <option value="">Any</option><option value="30">≤30 min</option><option value="45">≤45 min</option><option value="60">≤60 min</option></select></label>
        <label className="filter-pill">Price<select value={price} onChange={e => { setPrice(e.target.value); resetPage(); }}>
          <option value="">Any</option><option value="300">≤₹300</option><option value="500">≤₹500</option><option value="1000">≤₹1,000</option></select></label>
        <button className="text-button" onClick={clear}>Clear</button>
      </div>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="result-count" aria-live="polite">{results.length} restaurants</div>
    {loading ? <div className="restaurant-grid">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="card-skeleton"/>)}</div> :
      results.length ? <div className="restaurant-grid">{results.slice((current - 1) * 8, current * 8).map(r => <div className="card-slot" key={r.id}>{renderCard(r)}</div>)}</div> :
      <EmptyState icon={<Store size={24}/>} title="No restaurants found">Try clearing a filter or changing your search.</EmptyState>}
    <div className="pagination"><button aria-label="Previous page" disabled={current === 1} onClick={() => setPage(current - 1)}><ArrowLeft size={16}/></button>
      <span>Page {current} of {pages}</span><button aria-label="Next page" disabled={current === pages} onClick={() => setPage(current + 1)}><ArrowRight size={16}/></button></div>
  </section>;
}
