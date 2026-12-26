import type { Metadata } from "next";
import { Hanken_Grotesk } from "next/font/google";
import { SiteHeader } from "@/components/site-header";
import "./globals.css";

const hanken = Hanken_Grotesk({
  variable: "--font-hanken",
  subsets: ["latin"],
});

// One of the themes in themes.css.
const THEME = "neon";

export const metadata: Metadata = {
  title: { default: "Poker Analysis", template: "%s | Poker Analysis" },
  description: "Explore your poker hands and ask questions about your game.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme={THEME} className={`${hanken.variable} antialiased`}>
      <body className="flex h-dvh flex-col font-sans">
        <SiteHeader />
        <main className="flex min-h-0 flex-1 flex-col">{children}</main>
      </body>
    </html>
  );
}
