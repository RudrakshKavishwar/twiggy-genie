import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import "./polish.css";
import "./design.css";

const bodyFont = localFont({ src: "./fonts/DMSans.woff2", weight: "400 800", variable: "--font-body", display: "swap" });
const displayFont = localFont({ src: "./fonts/Fraunces.woff2", weight: "600", variable: "--font-display", display: "swap" });

export const metadata: Metadata = {
  title: "Twiggy Genie",
  description: "Your thoughtful food ordering assistant.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" className={`${bodyFont.variable} ${displayFont.variable}`}><body>{children}</body></html>;
}
