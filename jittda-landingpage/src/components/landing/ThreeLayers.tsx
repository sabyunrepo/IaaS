import { Github, Radio, Target } from "lucide-react";

const layers = [
  {
    n: "01",
    icon: Github,
    title: "GitHub-Based Question Deck",
    sub: "Before the interview",
    desc: "Analyzes the candidate's repositories to surface 15+ tailored questions — with intent and model answers for non-technical interviewers.",
    accent: "Pre-loaded",
  },
  {
    n: "02",
    icon: Radio,
    title: "Live Probing Follow-ups",
    sub: "During the interview · < 500ms",
    desc: "Detects keywords, vague answers and logic gaps in real time. Pops in-context follow-up questions powered by Groq LLM inference.",
    accent: "Real-time",
  },
  {
    n: "03",
    icon: Target,
    title: "Topic Coverage Tracking",
    sub: "Live throughout",
    desc: "Maps JD competencies to the conversation, scoring each in real time. Flags uncovered areas before time runs out.",
    accent: "Live JD match",
  },
];

export const ThreeLayers = () => {
  return (
    <section id="solution" className="py-24 md:py-32 border-t border-border/50">
      <div className="container">
        <p className="text-sm text-primary tracking-widest uppercase">The Copilot Stack</p>
        <h2 className="mt-3 text-3xl md:text-5xl font-bold tracking-tight max-w-3xl">
          Three Layers of Intelligence —{" "}
          <span className="text-gradient-primary">Working Live.</span>
        </h2>

        <div className="mt-14 grid md:grid-cols-3 gap-5">
          {layers.map((l) => (
            <div
              key={l.n}
              className="group relative p-7 rounded-2xl border border-border bg-card hover:border-primary/40 transition-colors overflow-hidden"
            >
              <div className="absolute -top-10 -right-10 w-40 h-40 rounded-full bg-primary/5 blur-2xl group-hover:bg-primary/10 transition-colors" />
              <div className="relative">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs text-muted-foreground">{l.n}</span>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-primary/10 text-primary">
                    {l.accent}
                  </span>
                </div>
                <div className="mt-5 w-11 h-11 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
                  <l.icon className="w-5 h-5" />
                </div>
                <h3 className="mt-5 text-lg font-semibold">{l.title}</h3>
                <p className="mt-1 text-xs font-mono text-primary/80">{l.sub}</p>
                <p className="mt-3 text-sm text-muted-foreground leading-relaxed">
                  {l.desc}
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
