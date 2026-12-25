import { useId } from "react";

export type CuisineTheme = "north" | "south" | "chinese" | "street" | "dessert";
export function cuisineTheme(cuisine: string): CuisineTheme {
  const text = cuisine.toLowerCase();
  if (/south|dosa|udupi/.test(text)) return "south";
  if (/chinese|indo.?chinese|asian/.test(text)) return "chinese";
  if (/dessert|sweet|bakery|ice cream/.test(text)) return "dessert";
  if (/street|chaat|chaat|snack|fast food/.test(text)) return "street";
  return "north";
}
export function avatarTone(name: string): number {
  return Array.from(name).reduce((hash, char) => (hash * 31 + char.charCodeAt(0)) >>> 0, 7) % 6;
}

/** Small, self-contained illustrations used across the catalog. */
export default function CuisineArt({ theme, className = "" }: { theme: CuisineTheme; className?: string }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const colors = { north: ["#f7aa49", "#c9502c"], south: ["#f6c964", "#b76b27"],
    chinese: ["#ed8866", "#9c392c"], street: ["#e6bc5e", "#ad5830"], dessert: ["#eaa2ad", "#aa5275"] }[theme];
  return <svg className={className} viewBox="0 0 240 190" aria-hidden="true">
    <defs>
      <linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop stopColor="#fff8e9"/><stop offset="1" stopColor="#e0c4a8"/></linearGradient>
      <radialGradient id={id + "food"}><stop stopColor={colors[0]}/><stop offset="1" stopColor={colors[1]}/></radialGradient>
    </defs>
    <ellipse cx="122" cy="164" rx="88" ry="12" fill="#321337" opacity=".18"/>
    <ellipse cx="120" cy="94" rx="94" ry="79" fill={`url(#${id})`}/>
    <ellipse cx="120" cy="89" rx="82" ry="67" fill="#fff4dd" stroke="#d6ae87" strokeWidth="2"/>
    {theme === "north" && <>
      <ellipse cx="115" cy="88" rx="65" ry="53" fill={`url(#${id}food)`}/>
      {Array.from({ length: 14 }, (_, i) => {
        const a = i * 2.4, r = 12 + Math.sqrt(i / 14) * 42;
        return <rect key={i} x={108 + Math.cos(a) * r} y={82 + Math.sin(a) * r * .8} width="13" height="10" rx="3" fill="#f9cf83" transform={`rotate(${i * 27} ${115 + Math.cos(a) * r} ${87 + Math.sin(a) * r * .8})`}/>;
      })}
      <path d="M84 87q30-23 61-3M101 108q23-15 43-8" stroke="#fff0be" strokeWidth="3" fill="none" strokeLinecap="round"/>
    </>}
    {theme === "south" && <>
      <ellipse cx="158" cy="106" rx="19" ry="16" fill="#8caa69"/>
      <path d="M49 103Q90 33 165 59L76 126Q57 125 49 103" fill={`url(#${id}food)`} stroke="#b56f2b" strokeWidth="2"/>
      {Array.from({ length: 7 }, (_, i) => <path key={i} d={`M${67 + i * 11} ${95 - i * 5}l15 9`} stroke="#bd7831" opacity=".65" strokeWidth="2"/>)}
    </>}
    {theme === "chinese" && <>
      <ellipse cx="120" cy="90" rx="66" ry="49" fill={`url(#${id}food)`}/>
      {Array.from({ length: 12 }, (_, i) => <path key={i} d={`M${68 + i * 3} ${65 + i * 4}q24 -15 45 0t45 0`} fill="none" stroke="#ffd38c" strokeWidth="3" strokeLinecap="round"/>)}
    </>}
    {theme === "street" && <>
      <ellipse cx="120" cy="90" rx="65" ry="49" fill={`url(#${id}food)`}/>
      {Array.from({ length: 15 }, (_, i) => <circle key={i} cx={120 + Math.cos(i * 2.4) * Math.sqrt(i / 15) * 54} cy={90 + Math.sin(i * 2.4) * Math.sqrt(i / 15) * 37} r="7" fill={i % 3 ? "#f4cb77" : "#b95d32"} stroke="#a35e30"/>)}
    </>}
    {theme === "dessert" && <>
      {[0, 1, 2].map((n) => <g key={n}><ellipse cx={83 + n * 36} cy={96 - (n % 2) * 20} rx="21" ry="19" fill={`url(#${id}food)`} stroke="#a75560" strokeWidth="2"/>
        <path d={`M${73 + n * 36} ${87 - (n % 2) * 20}q8 -6 15 -2`} stroke="#ffe3d3" strokeWidth="3" fill="none" strokeLinecap="round"/></g>)}
    </>}
    <path d="M55 62q8-12 21-19" fill="none" stroke="#fffaf0" strokeWidth="4" strokeLinecap="round" opacity=".9"/>
  </svg>;
}
