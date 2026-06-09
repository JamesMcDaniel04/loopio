"use client";

import {
  Boxes,
  Braces,
  ChartNoAxesCombined,
  FlaskConical,
  Inbox,
  KeyRound,
  Menu,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

const nav = [
  { href: "/", label: "Control room", icon: ChartNoAxesCombined },
  { href: "/import", label: "Import traces", icon: Inbox },
  { href: "/review", label: "Review queue", icon: Braces },
  { href: "/datasets", label: "Datasets", icon: Boxes },
  { href: "/jobs", label: "Candidates", icon: FlaskConical },
  { href: "/settings", label: "Provider keys", icon: KeyRound },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  return (
    <div className="shell">
      <button className="mobile-menu" onClick={() => setOpen(!open)} aria-label="Toggle navigation">
        {open ? <X /> : <Menu />}
      </button>
      <aside className={open ? "sidebar open" : "sidebar"}>
        <Link className="brand" href="/" onClick={() => setOpen(false)}>
          <span className="brand-mark">LF</span>
          <span>
            <strong>LoopForge</strong>
            <small>training workbench</small>
          </span>
        </Link>
        <nav>
          {nav.map((item, index) => {
            const Icon = item.icon;
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                className={active ? "active" : ""}
                href={item.href}
                onClick={() => setOpen(false)}
              >
                <span className="nav-index">0{index + 1}</span>
                <Icon size={17} />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="sidebar-note">
          <span className="signal" />
          <div>
            <strong>Single workspace</strong>
            <small>Provider-neutral data lineage</small>
          </div>
        </div>
      </aside>
      <main>{children}</main>
    </div>
  );
}
