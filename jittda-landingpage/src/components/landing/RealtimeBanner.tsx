import realtimeWave from "@/assets/realtime-wave.png";

export const RealtimeBanner = () => {
  return (
    <section className="relative py-20 md:py-28 border-t border-border/50 overflow-hidden">
      <img
        src={realtimeWave}
        alt=""
        loading="lazy"
        className="absolute inset-0 w-full h-full object-cover opacity-40"
      />
      <div className="absolute inset-0 bg-gradient-to-r from-background via-background/70 to-transparent" />
      <div className="container relative">
        <div className="max-w-2xl">
          <p className="text-sm text-primary tracking-widest uppercase font-mono">
            &lt; 500ms latency
          </p>
          <h2 className="mt-3 text-3xl md:text-5xl font-bold tracking-tight">
            From <span className="text-gradient-primary">spoken word</span> to{" "}
            smart follow-up — in real time.
          </h2>
          <p className="mt-5 text-muted-foreground text-lg">
            Powered by channel-separated STT and Groq LLM inference, Jittda
            generates the right next question while the answer is still landing.
          </p>
        </div>
      </div>
    </section>
  );
};
