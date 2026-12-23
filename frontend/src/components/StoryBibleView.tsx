import { useState } from "react";
import {
  Users,
  TrendingUp,
  Globe,
  Zap,
  GitFork,
  Clock,
  ShieldCheck,
  Type,
  Calendar,
  StickyNote,
} from "lucide-react";
import { ModulesView, ModuleKind } from "./ModulesView";

const TABS: { key: ModuleKind; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: "characters", label: "Characters", icon: Users },
  { key: "world", label: "World", icon: Globe },
  { key: "plot", label: "Plot", icon: GitFork },
  { key: "timeline", label: "Timeline", icon: Clock },
  { key: "progress", label: "Progress", icon: TrendingUp },
  { key: "systems", label: "Power", icon: Zap },
  { key: "style", label: "Style", icon: Type },
  { key: "tests", label: "Tests", icon: ShieldCheck },
  { key: "release", label: "Release", icon: Calendar },
  { key: "notes", label: "Notes", icon: StickyNote },
];

export function StoryBibleView({
  novelId,
  initialTab = "characters",
  onNext,
}: {
  novelId: string;
  initialTab?: ModuleKind;
  onNext?: () => void;
}) {
  const [tab, setTab] = useState<ModuleKind>(initialTab);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-stone-100">1. World &amp; Cast</h1>
          <p className="text-xs text-stone-400">
            Shape your world design, characters (persona, backstory, capabilities), and story rules.
          </p>
        </div>
        {onNext && (
          <button className="btn-primary" onClick={onNext}>
            Next: Story &amp; Chapters →
          </button>
        )}
      </div>

      {/* Calm horizontal sub-navigation */}
      <div className="flex flex-wrap gap-1 rounded-lg border border-stone-800 bg-stone-900 p-1">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.key;
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                active
                  ? "bg-amber-600/20 text-amber-400 shadow-sm"
                  : "text-stone-400 hover:bg-stone-800/60 hover:text-stone-100"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      <ModulesView key={`${novelId}:${tab}`} novelId={novelId} module={tab} />
    </div>
  );
}
