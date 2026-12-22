import { useEffect, useState } from "react";

const transcript = [
  { speaker: "Interviewer", color: "text-muted-foreground", text: "Tell me about how you optimized that PostgreSQL query." },
  { speaker: "Candidate", color: "text-foreground", text: "Sure, I added an index on the user_id column and saw a big improvement..." },
];

const coverage = [
  { label: "React / TypeScript", pct: 82 },
  { label: "System Design", pct: 45 },
  { label: "PostgreSQL", pct: 68 },
  { label: "Communication", pct: 54 },
];

// Static waveform bar heights so they render consistently
const waveBars = Array.from({ length: 48 }, (_, i) => 20 + Math.abs(Math.sin(i * 0.7)) * 70);

export const LiveCopilotMock = () => {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1200);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="relative rounded-2xl border border-border bg-card/60 backdrop-blur-sm shadow-[0_0_60px_-15px_hsl(var(--primary)/0.3)] overflow-hidden">
      {/* Top status bar */}
      <div className="flex items-center justify-between gap-2 px-3 sm:px-5 py-3 border-b border-border bg-background/40">
        <div className="flex items-center gap-2 sm:gap-3 min-w-0">
          <div className="flex gap-1.5 shrink-0">
            <span className="w-2.5 h-2.5 rounded-full bg-destructive/60" />
            <span className="w-2.5 h-2.5 rounded-full bg-warning/60" />
            <span className="w-2.5 h-2.5 rounded-full bg-primary/60" />
          </div>
          <span className="text-[10px] sm:text-xs font-mono text-muted-foreground truncate">jittda · live session</span>
        </div>
        <div className="flex items-center gap-2 text-[10px] sm:text-xs shrink-0">
          <span className="relative flex w-2 h-2">
            <span className="absolute inset-0 rounded-full bg-primary animate-ping opacity-75" />
            <span className="relative w-2 h-2 rounded-full bg-primary" />
          </span>
          <span className="text-primary font-mono">REC 00:14:32</span>
        </div>
      </div>

      <div className="grid md:grid-cols-3 gap-px bg-border">
        {/* Zone 1: Live transcript */}
        <div className="bg-card p-4 sm:p-5 min-w-0">
          <p className="text-[10px] uppercase tracking-widest text-muted-foreground mb-3">
            Live Transcript · Channel-Separated STT
          </p>
          <div className="space-y-3 text-sm">
            {transcript.map((t, i) => (
              <div key={i}>
                <p className={`text-[11px] font-mono uppercase tracking-wider ${i === 0 ? "text-muted-foreground" : "text-primary"}`}>
                  {t.speaker}
                </p>
                <p className={`mt-1 leading-relaxed ${t.color}`}>{t.text}</p>
              </div>
            ))}
            <div className="flex items-end gap-[2px] sm:gap-1 h-10 mt-2 w-full">
              {waveBars.map((h, i) => (
                <span
                  key={i}
                  className="flex-1 min-w-0 rounded-full bg-primary/60"
                  style={{
                    height: `${h * (0.6 + ((i + tick) % 5) * 0.08)}%`,
                    transition: "height 600ms ease",
                  }}
                />
              ))}
            </div>
          </div>
        </div>

        {/* Zone 2: AI suggested follow-up */}
        <div className="bg-card p-4 sm:p-5 relative min-w-0">
          <p className="text-[10px] uppercase tracking-widest text-muted-foreground mb-3 flex items-center gap-2">
            <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse-dot" />
            AI Probing · Suggested Follow-up
          </p>
          <div className="rounded-lg border border-primary/40 bg-primary/5 p-4 relative">
            <p className="text-[10px] font-mono text-primary mb-2">GENERATED IN 412ms</p>
            <p className="text-sm text-foreground leading-relaxed">
              "Did you consider <span className="text-primary">composite indexing</span> instead?
              How would query patterns change with 10x the data volume?"
            </p>
            <div className="mt-3 flex gap-1.5 text-[10px]">
              <span className="px-2 py-0.5 rounded bg-primary/10 text-primary font-mono">DATABASE</span>
              <span className="px-2 py-0.5 rounded bg-secondary text-muted-foreground font-mono">DEPTH-PROBE</span>
            </div>
          </div>

          <div className="mt-4 rounded-lg border border-border bg-background/40 p-3">
            <p className="text-[10px] font-mono text-muted-foreground mb-1.5">PRE-LOADED · GITHUB-BASED</p>
            <p className="text-xs text-foreground/90">
              Explain the trade-offs of B-tree vs Hash indexes in PostgreSQL.
            </p>
          </div>
        </div>

        {/* Zone 3: Coverage tracking */}
        <div className="bg-card p-4 sm:p-5 min-w-0">
          <p className="text-[10px] uppercase tracking-widest text-muted-foreground mb-3">
            JD Coverage · Live Tracking
          </p>
          <div className="space-y-3.5">
            {coverage.map((c) => (
              <div key={c.label}>
                <div className="flex justify-between text-xs mb-1.5">
                  <span className="text-foreground/90">{c.label}</span>
                  <span className="font-mono text-muted-foreground">{c.pct}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-secondary overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-primary/70 to-primary"
                    style={{ width: `${c.pct}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
          <div className="mt-5 p-3 rounded-lg border border-warning/30 bg-warning/5">
            <p className="text-[10px] font-mono text-warning mb-1">⚠ UNCOVERED</p>
            <p className="text-xs text-foreground/90">
              Architecture & Scalability not yet probed
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
