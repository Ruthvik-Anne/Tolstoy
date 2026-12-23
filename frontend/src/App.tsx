import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  LayoutGrid,
  PenTool,
  Library,
  BarChart3,
  GitBranch,
  Settings,
  Plus,
  FolderOpen,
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
import { StoryBibleView } from "./components/StoryBibleView";
import { AuditView } from "./components/AuditView";
import { GitView } from "./components/GitView";
import { SettingsView } from "./components/SettingsView";
import { PluginsView } from "./components/PluginsView";

type ViewKey =
  | "storyboard"
  | "review"
  | "bible"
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
  const [showOpenModal, setShowOpenModal] = useState(false);
  const [openFolderPath, setOpenFolderPath] = useState("");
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
          // Non-fatal if no AI provider configured yet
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

  const flowItems: { key: ViewKey; label: string; sub: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { key: "bible", label: "Story Bible", sub: "Cast, world & rules", icon: Library },
    { key: "storyboard", label: "Plan Chapters", sub: "Board & arc pacing", icon: LayoutGrid },
    { key: "review", label: "Write & Review", sub: "Draft, check & polish", icon: PenTool },
    { key: "audit", label: "Check & Export", sub: "Audit, EPUB & DPO", icon: BarChart3 },
    { key: "git", label: "History", sub: "Checkpoints & branches", icon: GitBranch },
  ];

  return (
    <div className="flex h-screen overflow-hidden bg-stone-950 text-stone-100">
      {/* Calm, Flow-First Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col border-r border-stone-800 bg-stone-900/80">
        {/* Brand + Theme Toggle */}
        <div className="flex items-center justify-between border-b border-stone-800 px-4 py-3.5">
          <div className="flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-amber-500" />
            <div>
              <div className="text-sm font-bold tracking-tight text-stone-100">Tolstoy</div>
              <div className="text-[10px] text-stone-500">Web Novel Studio</div>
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

        {/* Compact Novel Picker + Actions */}
        <div className="space-y-2 border-b border-stone-800 p-3">
          <select
            className="input text-xs font-medium"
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
          <div className="grid grid-cols-2 gap-1.5">
            <button className="btn-primary justify-center py-1.5 text-[11px]" onClick={() => setShowNewModal(true)}>
              <Plus className="h-3.5 w-3.5" /> New
            </button>
            <button className="btn-secondary justify-center py-1.5 text-[11px]" onClick={() => setShowOpenModal(true)}>
              <FolderOpen className="h-3.5 w-3.5" /> Open
            </button>
          </div>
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
                    <button onClick={() => setSearchResults([])} className="hover:text-stone-100">
                      Close
                    </button>
                  </div>
                  {searchResults.map((r, i) => (
                    <div key={i} className="border-t border-stone-800 py-1.5 text-[11px]">
                      <div className="font-medium text-amber-400">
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

        {/* Clear 5-Item Writing Flow */}
        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          <div className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-wider text-stone-500">
            Workspace Flow
          </div>
          {flowItems.map((item) => {
            const Icon = item.icon;
            const active = view === item.key;
            return (
              <button
                key={item.key}
                onClick={() => setView(item.key)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left transition-colors ${
                  active
                    ? "bg-amber-600/20 text-amber-400"
                    : "text-stone-300 hover:bg-stone-800/70 hover:text-stone-100"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold">{item.label}</div>
                  <div className="truncate text-[10px] text-stone-500">{item.sub}</div>
                </div>
              </button>
            );
          })}
        </nav>

        {/* Footer System Links */}
        <div className="space-y-1 border-t border-stone-800 p-3">
          <button
            onClick={() => setView("plugins")}
            className={`flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
              view === "plugins"
                ? "bg-amber-600/20 text-amber-400"
                : "text-stone-400 hover:bg-stone-800/70 hover:text-stone-100"
            }`}
          >
            <Puzzle className="h-3.5 w-3.5" /> Plugins
          </button>
          <button
            onClick={() => setView("settings")}
            className={`flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
              view === "settings"
                ? "bg-amber-600/20 text-amber-400"
                : "text-stone-400 hover:bg-stone-800/70 hover:text-stone-100"
            }`}
          >
            <Settings className="h-3.5 w-3.5" /> AI &amp; Settings
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto p-6">
        {view === "settings" ? (
          <SettingsView />
        ) : view === "plugins" ? (
          <PluginsView />
        ) : !activeNovel ? (
          <div className="mx-auto mt-20 max-w-lg rounded-xl border border-stone-800 bg-stone-900 p-8 text-center shadow-sm">
            <BookOpen className="mx-auto h-10 w-10 text-amber-500" />
            <h1 className="mt-4 text-2xl font-bold text-stone-100">Welcome to Tolstoy</h1>
            <p className="mt-2 text-sm text-stone-400">
              Start a new serialized novel, or open an existing folder. AI handles the heavy lifting while you stay the Director.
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
            novelTitle={activeNovel.metadata.title}
            storyboard={storyboard}
            onUpdate={setStoryboard}
            onOpenChapter={(chId) => {
              setActiveChapterId(chId);
              setView("review");
            }}
            onNavigate={(target) => setView(target)}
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
              No chapters yet. Create your first chapter in Plan Chapters.
            </div>
          )
        ) : view === "bible" ? (
          <StoryBibleView novelId={activeNovel.id} />
        ) : view === "audit" ? (
          <AuditView novelId={activeNovel.id} />
        ) : (
          <GitView novelId={activeNovel.id} />
        )}
      </main>

      {/* Open Existing Folder Modal */}
      {showOpenModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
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

      {/* New Novel / Story Architect Modal */}
      {showNewModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-lg space-y-4 rounded-xl border border-stone-700 bg-stone-900 p-6 shadow-2xl">
            <div>
              <h3 className="text-lg font-semibold text-stone-100">Create Novel &amp; Story Architect</h3>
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
