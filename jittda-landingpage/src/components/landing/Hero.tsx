import { Button } from "@/components/ui/button";
import { ArrowRight, Mic } from "lucide-react";
import { LiveCopilotMock } from "./LiveCopilotMock";
import { useEarlyAccess } from "@/contexts/EarlyAccessContext";

export const Hero = () => {
  const { openDialog, waitlistCount } = useEarlyAccess();
  return (
    <section className="relative overflow-hidden pt-32 pb-20 md:pt-40 md:pb-28">
      <div className="absolute inset-0 grid-bg pointer-events-none" />
      <div
        className="absolute inset-0 pointer-events-none"
        style={{ background: "var(--gradient-hero)" }}
      />

      <div className="container relative">
        <div className="max-w-3xl mx-auto text-center animate-fade-up">
          <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-primary/30 bg-primary/5 text-xs text-primary">
            <span className="relative flex w-2 h-2">
              <span className="absolute inset-0 rounded-full bg-primary animate-ping opacity-75" />
              <span className="relative w-2 h-2 rounded-full bg-primary" />
            </span>
            LIVE · Real-Time Interview Copilot
          </span>

          <h1 className="mt-6 text-5xl md:text-7xl font-bold tracking-tight leading-[1.05]">
            The AI Copilot That{" "}
            <span className="text-gradient-primary">Listens, Thinks, and Asks</span>{" "}
            With You.
          </h1>

          <p className="mt-6 text-lg text-muted-foreground max-w-2xl mx-auto">
            Real-time speech analysis. Live follow-up suggestions in under 500ms.
            Topic coverage tracking — all while your interview is happening.
          </p>

          <div className="mt-8 flex flex-wrap justify-center items-center gap-3">
            <Button size="lg" className="font-medium" onClick={openDialog}>
              Request Early Access <ArrowRight className="ml-1 h-4 w-4" />
            </Button>
            <Button size="lg" variant="secondary" className="font-medium" asChild>
              <a href="/demo">
                <Mic className="mr-1 h-4 w-4" /> See Live Demo
              </a>
            </Button>
          </div>

          {waitlistCount !== null && waitlistCount > 0 && (
            <p className="mt-6 text-xs text-muted-foreground">
              Join {waitlistCount}+ teams on the early access list
            </p>
          )}
        </div>

        <div className="mt-16 md:mt-20 animate-fade-up [animation-delay:200ms]">
          <LiveCopilotMock />
        </div>
      </div>
    </section>
  );
};
