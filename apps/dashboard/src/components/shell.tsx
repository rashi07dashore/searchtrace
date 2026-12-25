"use client";

import {
  Activity,
  FileSearch,
  FlaskConical,
  LayoutDashboard,
  ListTree,
  Repeat2,
  Settings,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "cn";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { type Page, type Project, useApi } from "@/lib/api";
import { chooseProject, useProject } from "@/lib/project";

const NAVIGATION = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/sessions", label: "Sessions", icon: ListTree },
  { href: "/executions", label: "Executions", icon: Activity },
  { href: "/investigations", label: "Investigations", icon: FileSearch },
  { href: "/reproduction-cases", label: "Reproduction cases", icon: Repeat2 },
  { href: "/experiments", label: "Experiments", icon: FlaskConical },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="min-h-dvh md:grid md:grid-cols-[13rem_minmax(0,1fr)]">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-card focus:p-2"
      >
        Skip to content
      </a>
      <aside className="border-b md:sticky md:top-0 md:h-dvh md:border-r md:border-b-0">
        <div className="flex items-center justify-between gap-3 px-4 py-3 md:block md:py-5">
          <Link href="/" className="text-base font-semibold tracking-tight">
            Search<span className="text-brand">Trace</span>
          </Link>
          <div className="md:mt-4">
            <ProjectPicker />
          </div>
        </div>
        <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-2 pb-2 md:flex-col">
          {NAVIGATION.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex shrink-0 items-center gap-2.5 rounded-md px-2.5 py-1.5 text-muted-foreground hover:bg-muted hover:text-foreground",
                  active && "bg-muted text-foreground",
                )}
              >
                <Icon className={cn("size-4", active && "text-brand")} aria-hidden />
                {label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <main id="main" className="min-w-0 px-4 py-6 md:px-8">
        <div className="mx-auto max-w-6xl">{children}</div>
      </main>
    </div>
  );
}

function ProjectPicker() {
  const projects = useApi<Page<Project>>("/projects?limit=100");
  const selected = useProject();
  const items = projects.data?.items ?? [];
  // A stored choice can point to a project from another database.
  const known = items.some((project) => project.id === selected);
  if (projects.data && selected && !known) chooseProjectLater("");
  return (
    <NativeSelect
      aria-label="Project"
      size="sm"
      className="w-40 md:w-full"
      value={known ? selected : ""}
      onChange={(event) => chooseProject(event.target.value)}
    >
      <NativeSelectOption value="">All projects</NativeSelectOption>
      {items.map((project) => (
        <NativeSelectOption key={project.id} value={project.id}>
          {project.name}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  );
}

function chooseProjectLater(id: string) {
  queueMicrotask(() => chooseProject(id));
}
