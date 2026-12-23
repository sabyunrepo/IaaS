import { AlertTriangle, Clock, Users, BarChart3 } from "lucide-react";

const items = [
  {
    icon: Clock,
    title: "Forgetting the right follow-up",
    desc: "By the time you think of the perfect probing question, the moment has passed.",
  },
  {
    icon: Users,
    title: "Variable interviewer quality",
    desc: "Interview depth swings wildly between interviewers — and so does candidate experience.",
  },
  {
    icon: AlertTriangle,
    title: "Missing key competencies",
    desc: "You finish the interview only to realize half the JD requirements were never tested.",
  },
  {
    icon: BarChart3,
    title: "Gut-feel scoring",
    desc: "Without structured live evidence, evaluations rely on memory and intuition.",
  },
];

export const Problem = () => {
  return (
    <section id="problem" className="py-24 md:py-32 border-t border-border/50">
      <div className="container">
        <p className="text-sm text-primary tracking-widest uppercase">The Problem</p>
        <h2 className="mt-3 text-3xl md:text-5xl font-bold tracking-tight max-w-3xl">
          Every technical interview leaks signal in real time.
        </h2>

        <div className="mt-14 grid md:grid-cols-2 gap-5">
          {items.map((it) => (
            <div
              key={it.title}
              className="group p-6 rounded-xl border border-border bg-card hover:border-primary/40 transition-colors"
            >
              <div className="w-10 h-10 rounded-lg bg-primary/10 text-primary flex items-center justify-center mb-4">
                <it.icon className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-semibold">{it.title}</h3>
              <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
                {it.desc}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
