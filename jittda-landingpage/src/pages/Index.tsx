import { Navbar } from "@/components/landing/Navbar";
import { Hero } from "@/components/landing/Hero";
import { RealtimeBanner } from "@/components/landing/RealtimeBanner";
import { Problem } from "@/components/landing/Problem";
import { ThreeLayers } from "@/components/landing/ThreeLayers";
import { HowItWorks } from "@/components/landing/HowItWorks";
import { CtaFooter } from "@/components/landing/CtaFooter";
import { EarlyAccessProvider } from "@/contexts/EarlyAccessContext";

const Index = () => {
  return (
    <EarlyAccessProvider>
      <main className="min-h-screen bg-background text-foreground">
        <Navbar />
        <Hero />
        <RealtimeBanner />
        <Problem />
        <ThreeLayers />
        <HowItWorks />
        <CtaFooter />
      </main>
    </EarlyAccessProvider>
  );
};

export default Index;
