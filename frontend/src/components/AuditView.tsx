import { useEffect, useState } from "react";
import { Download, RefreshCw, AlertTriangle, CheckCircle2 } from "lucide-react";
import { api } from "../lib/api";
import { AuditReport } from "../lib/types";

export function AuditView({ novelId }: { novelId: string }) {
  const [report, setReport] = useState<AuditReport | null>(null);
  const [loading, setLoading] = useState(false);

  const runAudit = async () => {
    setLoading(true);
    try {
      const r = await api.get<AuditReport>(`/novels/${novelId}/engines/audit`);
      setReport(r);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runAudit();
  }, [novelId]);

  const exports = [
    { fmt: "markdown", label: "Markdown (.md)" },
    { fmt: "txt", label: "Plain Text (.txt)" },
    { fmt: "html", label: "HTML (.html)" },
    { fmt: "epub", label: "EPUB 3 (.epub)" },
    { fmt: "json", label: "Full JSON Bundle" },
    { fmt: "dpo", label: "DPO Voice Dataset (.jsonl)" },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-stone-100">Whole-Novel Audit & Export</h2>
          <p className="text-xs text-stone-400">
            Zero-token deterministic health scan across continuity, AI tells, thread debt, promises, and timeline math.
          </p>
        </div>
        <button className="btn-primary" onClick={runAudit} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Re-run Audit
        </button>
      </div>

      {/* Export Bar */}
      <div className="card">
        <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-stone-400">
          Export Manuscript & Voice Dataset
        </div>
        <div className="flex flex-wrap gap-2">
          {exports.map((ex) => (
            <a
              key={ex.fmt}
              href={`/api/novels/${novelId}/export/${ex.fmt}`}
              className="btn-secondary"
              download
            >
              <Download className="h-3.5 w-3.5" /> {ex.label}
            </a>
          ))}
        </div>
      </div>

      {report && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <div className="card">
              <div className="text-[11px] text-stone-400">Health Score</div>
              <div
                className={`mt-1 text-3xl font-bold ${
                  report.health_score >= 80
                    ? "text-emerald-400"
                    : report.health_score >= 50
                    ? "text-amber-400"
                    : "text-red-400"
                }`}
              >
                {report.health_score}/100
              </div>
            </div>
            <div className="card">
              <div className="text-[11px] text-stone-400">Total Words</div>
              <div className="mt-1 text-2xl font-semibold text-stone-100">
                {report.total_words.toLocaleString()}
              </div>
            </div>
            <div className="card">
              <div className="text-[11px] text-stone-400">Regression Issues</div>
              <div className="mt-1 text-2xl font-semibold text-stone-100">
                {report.regression_issues.length}
              </div>
            </div>
            <div className="card">
              <div className="text-[11px] text-stone-400">Avg AI-Tell Score</div>
              <div className="mt-1 text-2xl font-semibold text-amber-300">
                {report.ai_tell_summary.average_score}/100
              </div>
            </div>
          </div>

          {report.recommendations.length > 0 && (
            <div className="card border-amber-900/50 bg-amber-950/20">
              <div className="mb-2 text-xs font-semibold text-amber-300">Recommendations</div>
              <ul className="list-inside list-disc space-y-1 text-xs text-stone-200">
                {report.recommendations.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="card">
              <div className="mb-2 flex items-center justify-between">
                <span className="text-sm font-semibold text-stone-100">Continuity Regression Issues</span>
                {report.regression_issues.length === 0 && (
                  <span className="badge bg-emerald-950 text-emerald-300">
                    <CheckCircle2 className="mr-1 h-3 w-3" /> Clean
                  </span>
                )}
              </div>
              <div className="space-y-2 text-xs">
                {report.regression_issues.map((i, idx) => (
                  <div key={idx} className="rounded bg-stone-950 p-2.5">
                    <div className="flex items-center gap-1.5 font-medium text-red-300">
                      <AlertTriangle className="h-3.5 w-3.5" /> Ch {i.chapter_number} · {i.test_name}
                    </div>
                    <p className="mt-0.5 text-stone-300">{i.message}</p>
                  </div>
                ))}
                {report.regression_issues.length === 0 && (
                  <p className="text-stone-500">Zero regression errors detected.</p>
                )}
              </div>
            </div>

            <div className="card">
              <div className="mb-2 text-sm font-semibold text-stone-100">Thread-Debt Heatmap</div>
              <div className="space-y-2 text-xs">
                {report.thread_debt.map((t) => (
                  <div key={t.thread_id} className="flex items-center justify-between rounded bg-stone-950 p-2.5">
                    <div>
                      <div className="font-medium text-stone-200">{t.title}</div>
                      <div className="text-[11px] text-stone-500">
                        Silent {t.chapters_dormant} ch · Urgency {t.urgency}/10
                      </div>
                    </div>
                    <span
                      className={`badge ${
                        t.debt_score >= 20 ? "bg-red-950 text-red-300" : "bg-stone-800 text-stone-300"
                      }`}
                    >
                      Debt {t.debt_score}
                    </span>
                  </div>
                ))}
                {report.thread_debt.length === 0 && (
                  <p className="text-stone-500">No open dormant threads.</p>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
