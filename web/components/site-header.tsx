"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/", label: "Chat" },
  { href: "/player-data", label: "Player data" },
  { href: "/hand-reproducer", label: "Hand reproducer" },
];

export function SiteHeader() {
  const pathname = usePathname();

  return (
    <header className="shrink-0 border-b border-regal-navy bg-prussian-blue">
      <div className="flex h-14 items-stretch gap-4 px-4 sm:gap-8 sm:px-6">
        <span className="hidden items-center font-semibold tracking-tight sm:flex">
          Poker Analysis
        </span>
        <nav aria-label="Main" className="flex items-stretch gap-5 sm:gap-6">
          {TABS.map(({ href, label }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`flex items-center border-b-2 pt-0.5 text-[0.9375rem] whitespace-nowrap transition-colors ${
                  active
                    ? "border-school-bus-yellow text-mist"
                    : "border-transparent text-mist-dim hover:text-mist"
                }`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
