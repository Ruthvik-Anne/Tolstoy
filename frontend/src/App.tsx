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
  Puzzle,
  Sun,
  Moon,
  Menu,
  X,
  Trash2,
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
import { NewNovelChat } from "./components/NewNovelChat";
import { FirstRun } from "./components/privacy/FirstRun";
import { NovelContribution } from "./components/privacy/NovelContribution";

type ViewKey =
  | "new_chat"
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
  const [showOpenModal, setShowOpenModal] = useState(false);
  const [confirmRemoveNovel, setConfirmRemoveNovel] = useState(false);
  const [openFolderPath, setOpenFolderPath] = useState("");
  const [openFolderError, setOpenFolderError] = useState("");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [privacyVersion, setPrivacyVersion] = useState(0);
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

  const activeNovel = novels.find((n) => n.id === activeNovelId) || null;

  const flowItems: { key: ViewKey; label: string; sub: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { key: "bible", label: "1. World & Cast", sub: "World, personas & rules", icon: Library },
    { key: "storyboard", label: "2. Story & Chapters", sub: "Outline & chapter plan", icon: LayoutGrid },
    { key: "review", label: "3. Write Together", sub: "Chat left, draft right", icon: PenTool },
    { key: "audit", label: "4. Check & Export", sub: "Audit, EPUB, MD & DPO", icon: BarChart3 },
  ];

  const navigate = (next: ViewKey) => {
    setView(next);
    setMobileNavOpen(false);
  };

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-stone-950 text-stone-100 md:flex-row">
      {/* Mobile Header Bar */}
      <header className="flex items-center justify-between border-b border-stone-800 bg-stone-900 px-4 py-2.5 md:hidden">
        <button
          className="btn-ghost p-2"
          aria-label="Open navigation menu"
          onClick={() => setMobileNavOpen(true)}
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-amber-500" />
          <span className="text-sm font-bold text-stone-100">Tolstoy</span>
        </div>
        <button
          className="btn-ghost p-2"
          aria-label={darkMode ? "Switch to Light Theme" : "Switch to Dark Theme"}
          onClick={() => setDarkMode((d) => !d)}
        >
          {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </header>

      {/* Mobile Scrim */}
      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/40 md:hidden"
          onClick={() => setMobileNavOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Calm, Flow-First Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col border-r border-stone-800 bg-stone-900 transition-transform md:static md:w-60 md:translate-x-0 md:bg-stone-900/80 ${
          mobileNavOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {/* Brand + Theme Toggle */}
        <div className="flex items-center justify-between border-b border-stone-800 px-4 py-3.5">
          <div className="flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-amber-500" />
            <div>
              <div className="text-sm font-bold tracking-tight text-stone-100">Tolstoy</div>
              <div className="text-[10px] text-stone-500">Web Novel Studio</div>
            </div>
          </div>
          <div className="flex items-center gap-1">
            <button
              className="btn-ghost p-2"
              title={darkMode ? "Switch to Light Theme" : "Switch to Dark Theme"}
              aria-label={darkMode ? "Switch to Light Theme" : "Switch to Dark Theme"}
              onClick={() => setDarkMode((d) => !d)}
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button
              className="btn-ghost p-2 md:hidden"
              aria-label="Close navigation menu"
              onClick={() => setMobileNavOpen(false)}
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Compact Novel Picker + Actions */}
        <div className="space-y-2 border-b border-stone-800 p-3">
          <label className="sr-only" htmlFor="active-novel-select">Active novel</label>
          <select
            id="active-novel-select"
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
            <button className="btn-primary justify-center py-1.5 text-[11px]" onClick={() => navigate("new_chat")}>
              <Plus className="h-3.5 w-3.5" /> New
            </button>
            <button className="btn-secondary justify-center py-1.5 text-[11px]" onClick={() => { setOpenFolderError(""); setShowOpenModal(true); setMobileNavOpen(false); }}>
              <FolderOpen className="h-3.5 w-3.5" /> Open
            </button>
          </div>
          {activeNovel && (
            <button
              type="button"
              className="flex w-full items-center justify-center gap-1 rounded px-2 py-1 text-[10px] text-stone-500 transition-colors hover:bg-stone-800/70 hover:text-red-300"
              onClick={() => setConfirmRemoveNovel(true)}
            >
              <Trash2 className="h-3 w-3" /> Unregister from list (keeps files)
            </button>
          )}
          {activeNovel && (
            <div className="relative">
              <label className="sr-only" htmlFor="canon-search-input">Search canon</label>
              <input
                id="canon-search-input"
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
                onClick={() => navigate(item.key)}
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
            onClick={() => navigate("git")}
            className={`flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
              view === "git"
                ? "bg-amber-600/20 text-amber-400"
                : "text-stone-400 hover:bg-stone-800/70 hover:text-stone-100"
            }`}
          >
            <GitBranch className="h-3.5 w-3.5" /> History
          </button>
          <button
            onClick={() => navigate("plugins")}
            className={`flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
              view === "plugins"
                ? "bg-amber-600/20 text-amber-400"
                : "text-stone-400 hover:bg-stone-800/70 hover:text-stone-100"
            }`}
          >
            <Puzzle className="h-3.5 w-3.5" /> Plugins
          </button>
          <button
            onClick={() => navigate("settings")}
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
        {activeNovel && view !== "settings" && view !== "new_chat" && (
          <NovelContribution
            novelId={activeNovel.id}
            title={activeNovel.metadata.title}
            version={privacyVersion}
          />
        )}
        {view === "new_chat" ? (
          <NewNovelChat
            onCreated={async (novelId) => {
              await loadNovels();
              setActiveNovelId(novelId);
              setView("storyboard");
            }}
            onCancel={activeNovel ? () => setView("storyboard") : undefined}
          />
        ) : view === "settings" ? (
          <SettingsView />
        ) : view === "plugins" ? (
          <PluginsView />
        ) : !activeNovel ? (
          <NewNovelChat
            onCreated={async (novelId) => {
              await loadNovels();
              setActiveNovelId(novelId);
              setView("storyboard");
            }}
          />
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
              chapters={storyboard.chapters}
              onSelectChapter={(chId) => setActiveChapterId(chId)}
              onChapterSaved={() => loadNovelDetails(activeNovel.id)}
            />
          ) : (
            <div className="card text-sm text-stone-400">
              No chapters yet. Create your first chapter in 2. Story &amp; Chapters.
            </div>
          )
        ) : view === "bible" ? (
          <StoryBibleView
            novelId={activeNovel.id}
            onNext={() => setView("storyboard")}
          />
        ) : view === "audit" ? (
          <AuditView novelId={activeNovel.id} />
        ) : (
          <GitView novelId={activeNovel.id} />
        )}
      </main>

      <FirstRun onDone={() => setPrivacyVersion((v) => v + 1)} />

      {/* Open Existing Folder Modal */}
      {showOpenModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={() => setShowOpenModal(false)}
          onKeyDown={(e) => e.key === "Escape" && setShowOpenModal(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="open-folder-title"
            className="w-full max-w-md space-y-3 rounded-xl border border-stone-700 bg-stone-900 p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 id="open-folder-title" className="text-lg font-semibold text-stone-100">Open Existing Novel Folder</h3>
            <p className="text-xs text-stone-400">Enter the absolute path to a folder containing `novel.json`.</p>
            <label className="sr-only" htmlFor="open-folder-input">Folder path</label>
            <input
              id="open-folder-input"
              className="input"
              placeholder="/path/to/my-novel"
              value={openFolderPath}
              onChange={(e) => setOpenFolderPath(e.target.value)}
            />
            {openFolderError && <div className="text-xs text-red-300">{openFolderError}</div>}
            <div className="flex justify-end gap-2">
              <button className="btn-ghost" onClick={() => setShowOpenModal(false)}>Cancel</button>
              <button
                className="btn-primary"
                onClick={async () => {
                  if (!openFolderPath.trim()) return;
                  setOpenFolderError("");
                  try {
                    const res = await api.post<{ id: string }>("/novels/open", { folder_path: openFolderPath.trim() });
                    await loadNovels();
                    setActiveNovelId(res.id);
                    setView("storyboard");
                    setShowOpenModal(false);
                    setOpenFolderPath("");
                  } catch (e) {
                    setOpenFolderError(e instanceof Error ? e.message : "Could not open that folder.");
                  }
                }}
              >
                Open Novel
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Unregister Novel Confirmation Modal */}
      {confirmRemoveNovel && activeNovel && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={() => setConfirmRemoveNovel(false)}
          onKeyDown={(e) => e.key === "Escape" && setConfirmRemoveNovel(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="unregister-novel-title"
            className="w-full max-w-md space-y-3 rounded-xl border border-stone-700 bg-stone-900 p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 id="unregister-novel-title" className="text-lg font-semibold text-stone-100">
              Unregister &ldquo;{activeNovel.metadata.title}&rdquo;?
            </h3>
            <p className="text-xs text-stone-400">
              This only removes the novel from Tolstoy&apos;s workspace list. Your folder and all files at{" "}
              <span className="font-mono text-stone-300">{activeNovel.path}</span> stay untouched on disk.
            </p>
            <div className="flex justify-end gap-2">
              <button className="btn-ghost" onClick={() => setConfirmRemoveNovel(false)}>
                Cancel
              </button>
              <button
                className="btn-danger"
                onClick={async () => {
                  const removedId = activeNovel.id;
                  await api.delete(`/novels/${removedId}`);
                  setConfirmRemoveNovel(false);
                  const nextList = await api.get<NovelSummary[]>("/novels");
                  setNovels(nextList);
                  setActiveNovelId(nextList[0]?.id || null);
                }}
              >
                Unregister
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
