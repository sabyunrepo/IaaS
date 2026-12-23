import { Button } from "@/components/ui/button";
import { ArrowRight, Play } from "lucide-react";
import { useEarlyAccess } from "@/contexts/EarlyAccessContext";

const points = [
  "Built with input from startup hiring managers",
  "Designed for teams under 50 employees",
  "Early access program now open",
];

export const CtaFooter = () => {
  const { openDialog } = useEarlyAccess();
  return (
    <>
      <section className="py-24 md:py-32 border-t border-border/50">
        <div className="container">
          <p className="text-sm text-primary tracking-widest uppercase">Built for Startups</p>
          <h2 className="mt-3 text-3xl md:text-5xl font-bold tracking-tight max-w-3xl">
            Designed by People Who Hire Engineers
          </h2>
          <ul className="mt-10 space-y-3">
            {points.map((p) => (
              <li key={p} className="flex items-center gap-3 text-muted-foreground">
                <span className="w-1.5 h-1.5 rounded-full bg-primary" /> {p}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="relative py-24 md:py-32 border-t border-border/50 overflow-hidden">
        <div className="absolute inset-0 grid-bg pointer-events-none" />
        <div className="absolute inset-0 pointer-events-none" style={{ background: "var(--gradient-hero)" }} />
        <div className="container relative text-center">
          <h2 className="text-4xl md:text-6xl font-bold tracking-tight max-w-3xl mx-auto">
            Make Every Technical Interview <span className="text-gradient-primary">Structured.</span>
          </h2>
          <p className="mt-5 text-muted-foreground">
            Early access for startups hiring engineers in 2026.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Button size="lg" onClick={openDialog}>
              Request Early Access <ArrowRight className="ml-1 h-4 w-4" />
            </Button>
            <Button size="lg" variant="secondary" asChild>
              <a href="/demo">
                <Play className="mr-1 h-4 w-4" /> Try Demo
              </a>
            </Button>
          </div>
        </div>
      </section>

      <footer className="border-t border-border/50 py-10">
        <div className="container flex flex-col md:flex-row items-center justify-between gap-4 text-sm text-muted-foreground">
          <span className="font-bold tracking-[0.2em] text-foreground">JITTDA</span>
          <span>© {new Date().getFullYear()} Jittda. All rights reserved.</span>
        </div>
      </footer>
    </>
  );
};
