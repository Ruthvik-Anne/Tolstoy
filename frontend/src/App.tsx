import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  LayoutGrid,
  PenTool,
  Users,
  TrendingUp,
  Zap,
  Globe,
  GitFork,
  Clock,
  ShieldCheck,
  Type,
  Calendar,
  StickyNote,
  BarChart3,
  GitBranch,
  Settings,
  Plus,
  Search,
  Sparkles,
  Puzzle,
  Sun,
  Moon,
} from "lucide-react";
import { api } from "./lib/api";
import { NovelSummary, Storyboard } from "./lib/types";
import { StoryboardView } from "./components/StoryboardView";
import { ReviewStudio } from "./components/ReviewStudio";
import { ModulesView, ModuleKind } from "./components/ModulesView";
import { AuditView } from "./components/AuditView";
import { GitView } from "./components/GitView";
import { SettingsView } from "./components/SettingsView";
import { PluginsView } from "./components/PluginsView";

type ViewKey =
  | "storyboard"
  | "review"
  | ModuleKind
  | "audit"
  | "git"
  | "plugins"
  | "settings";

export default function App() {
  const [novels, setNovels] = useState<NovelSummary[]>([]);
  const [activeNovelId, setActiveNovelId] = useState<string | null>(null);
  const [storyboard, setStoryboard] = useState<Storyboard>({ volumes: [], arcs: [], chapters: [] });
  const [activeChapterId, setActiveChapterId] = useState<string | null>(null);
  const [view, setView] = useState<ViewKey>("storyboard");
  const [showNewModal, setShowNewModal] = useState(false);
  const [openFolderPath, setOpenFolderPath] = useState("");
  const [showOpenModal, setShowOpenModal] = useState(false);
  const [darkMode, setDarkMode] = useState<boolean>(() => {
    try {
      return localStorage.getItem("tolstoy_theme") === "dark";
    } catch {
      return false;
    }
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
    try {
      localStorage.setItem("tolstoy_theme", darkMode ? "dark" : "light");
    } catch {
      // ignore
    }
  }, [darkMode]);

  // New novel form
  const [newTitle, setNewTitle] = useState("");
  const [newGenre, setNewGenre] = useState("Web Novel");
  const [newPremise, setNewPremise] = useState("");
  const [newFolder, setNewFolder] = useState("");
  const [wizardQuestions, setWizardQuestions] = useState<string[]>([]);
  const [wizardAnswers, setWizardAnswers] = useState("");
  const [creating, setCreating] = useState(false);

  // Search
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<
    { doc_type: string; doc_id: string; title: string; snippet: string }[]
  >([]);

  const loadNovels = useCallback(async () => {
    const list = await api.get<NovelSummary[]>("/novels");
    setNovels(list);
    if (!activeNovelId && list.length > 0) {
      setActiveNovelId(list[0].id);
    }
  }, [activeNovelId]);

  const loadNovelDetails = useCallback(async (id: string) => {
    const data = await api.get<{ storyboard: Storyboard }>(`/novels/${id}`);
    setStoryboard(data.storyboard);
    if (data.storyboard.chapters.length > 0) {
      setActiveChapterId((prev) =>
        prev && data.storyboard.chapters.some((c) => c.id === prev)
          ? prev
          : data.storyboard.chapters[0].id
      );
    } else {
      setActiveChapterId(null);
    }
  }, []);

  useEffect(() => {
    loadNovels();
  }, [loadNovels]);

  useEffect(() => {
    if (activeNovelId) {
      loadNovelDetails(activeNovelId);
    }
  }, [activeNovelId, loadNovelDetails]);

  const handleSearch = async () => {
    if (!activeNovelId || !searchQuery.trim()) {
      setSearchResults([]);
      return;
    }
    const res = await api.get<typeof searchResults>(
      `/novels/${activeNovelId}/search?q=${encodeURIComponent(searchQuery)}`
    );
    setSearchResults(res);
  };

  const handleCreateNovel = async () => {
    if (!newTitle.trim()) return;
    setCreating(true);
    try {
      const created = await api.post<{ id: string }>("/novels", {
        title: newTitle.trim(),
        genre: newGenre.trim() || "Web Novel",
        premise: newPremise.trim(),
        folder_path: newFolder.trim() || undefined,
      });
      if (wizardAnswers.trim() && newPremise.trim()) {
        try {
          await api.post(`/novels/${created.id}/ai/setup/apply`, {
            title: newTitle.trim(),
            pitch: newPremise.trim(),
            answers: wizardAnswers.trim(),
          });
        } catch {
          // Non-fatal if user has no AI provider running yet
        }
      }
      await loadNovels();
      setActiveNovelId(created.id);
      setView("storyboard");
      setShowNewModal(false);
      setNewTitle("");
      setNewPremise("");
      setNewFolder("");
      setWizardQuestions([]);
      setWizardAnswers("");
    } finally {
      setCreating(false);
    }
  };

  const askArchitect = async () => {
    if (!newPremise.trim()) return;
    try {
      const res = await api.post<{ questions: string[] }>("/ai/setup/questions", {
        pitch: newPremise.trim(),
      });
      setWizardQuestions(res.questions || []);
    } catch {
      setWizardQuestions([
        "What tone and psychic distance do you want?",
        "What narrative shape fits best (weak-to-strong, OP, flat, anti-hero, slice-of-life)?",
        "Does this story use an explicit power system?",
      ]);
    }
  };

  const activeNovel = novels.find((n) => n.id === activeNovelId) || null;

  const navGroups: { label: string; items: { key: ViewKey; label: string; icon: React.ComponentType<{ className?: string }> }[] }[] = [
    {
      label: "Director Desk",
      items: [
        { key: "storyboard", label: "Storyboard", icon: LayoutGrid },
        { key: "review", label: "Review Studio", icon: PenTool },
      ],
    },
    {
      label: "Story Systems",
      items: [
        { key: "characters", label: "Characters", icon: Users },
        { key: "progress", label: "Progress", icon: TrendingUp },
        { key: "systems", label: "Power Systems", icon: Zap },
        { key: "world", label: "World", icon: Globe },
        { key: "plot", label: "Plot", icon: GitFork },
        { key: "timeline", label: "Timeline", icon: Clock },
        { key: "tests", label: "Regression Tests", icon: ShieldCheck },
        { key: "style", label: "Style Sheet", icon: Type },
        { key: "release", label: "Release Ops", icon: Calendar },
        { key: "notes", label: "Notes", icon: StickyNote },
      ],
    },
    {
      label: "Ops & Control",
      items: [
        { key: "audit", label: "Audit & Export", icon: BarChart3 },
        { key: "git", label: "Git & What-If", icon: GitBranch },
        { key: "plugins", label: "Plugins", icon: Puzzle },
        { key: "settings", label: "AI & Settings", icon: Settings },
      ],
    },
  ];

  const moduleKeys: ModuleKind[] = [
    "characters",
    "progress",
    "systems",
    "world",
    "plot",
    "timeline",
    "tests",
    "style",
    "release",
    "notes",
  ];

  return (
    <div className="flex h-screen overflow-hidden bg-stone-950 text-stone-100">
      {/* Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col border-r border-stone-800/80 bg-stone-950">
        <div className="flex items-center justify-between border-b border-stone-800/80 px-4 py-3.5">
          <div className="flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-amber-500" />
            <div>
              <div className="text-sm font-bold tracking-tight text-stone-100">Tolstoy</div>
              <div className="text-[10px] text-stone-500">Director&apos;s Web Novel Studio</div>
            </div>
          </div>
          <button
            className="btn-ghost p-1.5"
            title={darkMode ? "Switch to Light Theme" : "Switch to Dark Theme"}
            onClick={() => setDarkMode((d) => !d)}
          >
            {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>

        {/* Novel Switcher */}
        <div className="space-y-2 border-b border-stone-800/80 p-3">
          <select
            className="input text-xs"
            value={activeNovelId || ""}
            onChange={(e) => setActiveNovelId(e.target.value || null)}
          >
            {novels.length === 0 && <option value="">No novels yet</option>}
            {novels.map((n) => (
              <option key={n.id} value={n.id}>
                {n.metadata.title}
              </option>
            ))}
          </select>
          <button
            className="btn-primary w-full justify-center"
            onClick={() => setShowNewModal(true)}
          >
            <Plus className="h-3.5 w-3.5" /> New Novel / Setup
          </button>
          <button
            className="btn-secondary w-full justify-center text-[11px]"
            onClick={() => setShowOpenModal(true)}
          >
            Open Existing Folder
          </button>
          {activeNovel && (
            <div className="relative">
              <input
                className="input pl-7 text-xs"
                placeholder="Search canon..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSearch()}
              />
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-stone-500" />
              {searchResults.length > 0 && (
                <div className="absolute left-0 right-0 top-9 z-30 max-h-60 overflow-y-auto rounded-md border border-stone-700 bg-stone-900 p-2 shadow-xl">
                  <div className="mb-1 flex justify-between text-[10px] text-stone-400">
                    <span>{searchResults.length} match(es)</span>
                    <button onClick={() => setSearchResults([])} className="hover:text-stone-200">
                      Close
                    </button>
                  </div>
                  {searchResults.map((r, i) => (
                    <div key={i} className="border-t border-stone-800 py-1.5 text-[11px]">
                      <div className="font-medium text-amber-300">
                        [{r.doc_type}] {r.title}
                      </div>
                      <div className="line-clamp-2 text-stone-400">{r.snippet}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Navigation */}
        <nav className="flex-1 space-y-4 overflow-y-auto p-3">
          {navGroups.map((grp) => (
            <div key={grp.label}>
              <div className="mb-1 px-2 text-[10px] font-semibold uppercase tracking-wider text-stone-500">
                {grp.label}
              </div>
              <div className="space-y-0.5">
                {grp.items.map((item) => {
                  const Icon = item.icon;
                  const active = view === item.key;
                  return (
                    <button
                      key={item.key}
                      onClick={() => setView(item.key)}
                      className={`flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                        active
                          ? "bg-amber-600/20 text-amber-400"
                          : "text-stone-400 hover:bg-stone-900 hover:text-stone-100"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      {item.label}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto p-6">
        {view === "settings" ? (
          <SettingsView />
        ) : view === "plugins" ? (
          <PluginsView />
        ) : !activeNovel ? (
          <div className="mx-auto mt-20 max-w-lg rounded-xl border border-stone-800 bg-stone-900/60 p-8 text-center">
            <BookOpen className="mx-auto h-10 w-10 text-amber-500" />
            <h1 className="mt-4 text-2xl font-bold text-stone-100">Welcome to Tolstoy</h1>
            <p className="mt-2 text-sm text-stone-400">
              Open-source, local-first, provider-agnostic studio for serialized web novels.
              Create your first novel or configure your AI provider (Ollama free local or cloud API).
            </p>
            <div className="mt-6 flex justify-center gap-3">
              <button className="btn-primary" onClick={() => setShowNewModal(true)}>
                <Plus className="h-4 w-4" /> Create Novel
              </button>
              <button className="btn-secondary" onClick={() => setView("settings")}>
                <Settings className="h-4 w-4" /> Configure AI
              </button>
            </div>
          </div>
        ) : view === "storyboard" ? (
          <StoryboardView
            novelId={activeNovel.id}
            storyboard={storyboard}
            onUpdate={setStoryboard}
            onOpenChapter={(chId) => {
              setActiveChapterId(chId);
              setView("review");
            }}
          />
        ) : view === "review" ? (
          activeChapterId ? (
            <ReviewStudio
              novelId={activeNovel.id}
              chapterId={activeChapterId}
              onChapterSaved={() => loadNovelDetails(activeNovel.id)}
            />
          ) : (
            <div className="card text-sm text-stone-400">
              No chapters yet. Add a chapter in the Storyboard first.
            </div>
          )
        ) : view === "audit" ? (
          <AuditView novelId={activeNovel.id} />
        ) : view === "git" ? (
          <GitView novelId={activeNovel.id} />
        ) : moduleKeys.includes(view as ModuleKind) ? (
          <ModulesView key={`${activeNovel.id}:${view}`} novelId={activeNovel.id} module={view as ModuleKind} />
        ) : null}
      </main>

      {/* New Novel / Story Architect Modal */}
      {showOpenModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md space-y-3 rounded-xl border border-stone-700 bg-stone-900 p-6 shadow-2xl">
            <h3 className="text-lg font-semibold text-stone-100">Open Existing Novel Folder</h3>
            <p className="text-xs text-stone-400">Enter the absolute path to a folder containing `novel.json`.</p>
            <input
              className="input"
              placeholder="/path/to/my-novel"
              value={openFolderPath}
              onChange={(e) => setOpenFolderPath(e.target.value)}
            />
            <div className="flex justify-end gap-2">
              <button className="btn-ghost" onClick={() => setShowOpenModal(false)}>Cancel</button>
              <button
                className="btn-primary"
                onClick={async () => {
                  if (!openFolderPath.trim()) return;
                  const res = await api.post<{ id: string }>("/novels/open", { folder_path: openFolderPath.trim() });
                  await loadNovels();
                  setActiveNovelId(res.id);
                  setShowOpenModal(false);
                  setOpenFolderPath("");
                }}
              >
                Open Novel
              </button>
            </div>
          </div>
        </div>
      )}
      {showNewModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-lg space-y-4 rounded-xl border border-stone-700 bg-stone-900 p-6 shadow-2xl">
            <div>
              <h3 className="text-lg font-semibold text-stone-100">Create Novel & Story Architect</h3>
              <p className="text-xs text-stone-400">
                Creates a portable plain-file folder with its own internal Git repo.
              </p>
            </div>
            <div className="space-y-3">
              <input
                className="input"
                placeholder="Novel title..."
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  className="input"
                  placeholder="Genre (e.g. Progression Fantasy)"
                  value={newGenre}
                  onChange={(e) => setNewGenre(e.target.value)}
                />
                <input
                  className="input"
                  placeholder="Folder path (optional)"
                  value={newFolder}
                  onChange={(e) => setNewFolder(e.target.value)}
                />
              </div>
              <textarea
                className="input h-20"
                placeholder="Pitch your story in plain language..."
                value={newPremise}
                onChange={(e) => setNewPremise(e.target.value)}
              />
              <button className="btn-secondary text-xs" onClick={askArchitect}>
                <Sparkles className="h-3.5 w-3.5 text-amber-400" /> Ask Story Architect Questions (Optional)
              </button>
              {wizardQuestions.length > 0 && (
                <div className="space-y-2 rounded border border-stone-800 bg-stone-950 p-3 text-xs">
                  <ul className="list-inside list-disc space-y-1 text-amber-200">
                    {wizardQuestions.map((q, i) => (
                      <li key={i}>{q}</li>
                    ))}
                  </ul>
                  <textarea
                    className="input h-16"
                    placeholder="Your quick answers (AI will auto-configure Storyboard, Characters, World, Rules)..."
                    value={wizardAnswers}
                    onChange={(e) => setWizardAnswers(e.target.value)}
                  />
                </div>
              )}
            </div>
            <div className="flex justify-end gap-2">
              <button className="btn-ghost" onClick={() => setShowNewModal(false)}>
                Cancel
              </button>
              <button className="btn-primary" onClick={handleCreateNovel} disabled={creating || !newTitle.trim()}>
                {creating ? "Creating..." : "Create Novel"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
