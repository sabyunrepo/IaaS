import { Upload, Sparkles, Mic, ClipboardCheck } from "lucide-react";

const steps = [
  { icon: Upload, title: "Upload", desc: "Add JD and candidate profile" },
  { icon: Sparkles, title: "Generate", desc: "Get intelligence report & interview kit" },
  { icon: Mic, title: "Interview", desc: "Conduct structured technical interviews" },
  { icon: ClipboardCheck, title: "Evaluate", desc: "Structured scoring & comparison" },
];

export const HowItWorks = () => {
  return (
    <section id="how" className="py-24 md:py-32 border-t border-border/50">
      <div className="container">
        <p className="text-sm text-primary tracking-widest uppercase">How It Works</p>
        <h2 className="mt-3 text-3xl md:text-5xl font-bold tracking-tight max-w-3xl">
          Plug Into Your Existing Hiring Process.
        </h2>
        <p className="mt-4 text-muted-foreground max-w-2xl">
          No replacement of your ATS or existing tools required. Jittda layers on top of your current workflow.
        </p>

        <div className="mt-14 grid md:grid-cols-4 gap-5 relative">
          {steps.map((s, i) => (
            <div key={s.title} className="relative p-6 rounded-xl border border-border bg-card">
              <div className="text-xs font-mono text-primary">0{i + 1}</div>
              <div className="mt-3 w-10 h-10 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
                <s.icon className="w-5 h-5" />
              </div>
              <h3 className="mt-4 font-semibold">{s.title}</h3>
              <p className="mt-1.5 text-sm text-muted-foreground">{s.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
