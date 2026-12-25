"use client";

import { useId } from "react";

const palettes = [
  ["#ffb25d", "#e96c38", "#699744"],
  ["#f6d57a", "#cf7238", "#76a563"],
  ["#f18e75", "#bb493b", "#8caa55"],
  ["#dbb5ed", "#8d619e", "#77a16d"],
];

/** Decorative, locally rendered food art for the discovery surfaces. */
export default function FoodIllustration({ variant = 0, className = "" }: { variant?: number; className?: string }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const [gold, red, green] = palettes[variant % palettes.length];
  const leaves = Array.from({ length: 12 }, (_, i) => {
    const angle = i * Math.PI / 6;
    return { x: 120 + Math.cos(angle) * 57, y: 105 + Math.sin(angle) * 48, angle: i * 30 };
  });
  return <svg className={className} viewBox="0 0 240 220" aria-hidden="true">
    <defs>
      <linearGradient id={`${id}rim`} x1="0" y1="0" x2="1" y2="1">
        <stop stopColor="#fff8e8"/><stop offset="1" stopColor="#e8c79f"/>
      </linearGradient>
      <radialGradient id={`${id}food`}><stop stopColor={gold}/><stop offset="1" stopColor={red}/></radialGradient>
      <filter id={`${id}shadow`} x="-30%" y="-30%" width="160%" height="170%">
        <feGaussianBlur stdDeviation="6"/>
      </filter>
    </defs>
    <ellipse cx="121" cy="190" rx="85" ry="15" fill="#2b0f3a" opacity=".22" filter={`url(#${id}shadow)`}/>
    <ellipse cx="120" cy="112" rx="99" ry="91" fill={`url(#${id}rim)`}/>
    <ellipse cx="120" cy="106" rx="91" ry="82" fill="#fff2d9" stroke="#dfb98e" strokeWidth="2"/>
    <ellipse cx="120" cy="105" rx="77" ry="67" fill={`url(#${id}food)`}/>
    {leaves.map(({ x, y, angle }, i) => <g key={i} transform={`translate(${x} ${y}) rotate(${angle})`}>
      <ellipse rx="10" ry="5" fill={green}/><path d="M-7 0H7" stroke="#426942" strokeWidth="1" opacity=".6"/>
    </g>)}
    {Array.from({ length: 28 }, (_, i) => {
      const a = i * 2.39996, r = 10 + Math.sqrt(i / 28) * 48;
      return <ellipse key={i} cx={120 + Math.cos(a) * r} cy={105 + Math.sin(a) * r * .8}
        rx={i % 3 === 0 ? 8 : 5} ry={i % 3 === 0 ? 6 : 3}
        transform={`rotate(${i * 31} ${120 + Math.cos(a) * r} ${105 + Math.sin(a) * r * .8})`}
        fill={i % 4 === 0 ? "#b84932" : i % 3 === 0 ? "#fff1b9" : gold} stroke="#b76738" strokeWidth=".7"/>;
    })}
    <path d="M99 91q13-18 26-4M127 120q13-16 24-8" fill="none" stroke="#4e793d" strokeWidth="4" strokeLinecap="round"/>
    <path d="M39 74q12-23 33-32" fill="none" stroke="#fffaf0" strokeWidth="4" strokeLinecap="round" opacity=".8"/>
  </svg>;
}
