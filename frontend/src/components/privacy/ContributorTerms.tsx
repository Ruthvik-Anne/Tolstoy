import { useState } from "react";
import { api } from "../../lib/api";
import { ProgramStatus } from "./types";

export function ContributorTerms({ program }: { program: ProgramStatus }) {
  const [docs, setDocs] = useState("");
  const toggleDocs = async () => {
    if (docs) return setDocs("");
    const res = await api.get<{ terms: string; privacy: string }>("/privacy/terms");
    setDocs(`${res.terms}\n\n${res.privacy}`);
  };
  return (
    <div className="space-y-2 rounded-lg border border-stone-700 p-3 text-xs text-stone-300">
      <p>{program.statement}</p>
      <button type="button" className="btn-secondary text-[11px]" onClick={toggleDocs}>
        {docs ? "Hide" : "Read"} the Terms of Use and privacy notice
      </button>
      {docs && (
        <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded bg-stone-950 p-2 text-[10px]">
          {docs}
        </pre>
      )}
      <p className="font-semibold text-stone-200">What contributors get (no money, no dates):</p>
      <ul className="list-disc space-y-1 pl-5">
        {program.perks.map((perk) => (
          <li key={perk}>{perk}</li>
        ))}
      </ul>
      <p className="text-stone-400">
        To claim these, send your export with your contributor code. How to send it privately will
        be announced on the project page. Do not post story text in a public GitHub issue.
      </p>
    </div>
  );
}
