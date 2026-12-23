import { createContext, useContext, useState, useEffect, type ReactNode } from "react";
import EmailDialog from "@/components/landing/EmailDialog";

interface EarlyAccessContextType {
  openDialog: () => void;
  waitlistCount: number | null;
  incrementCount: () => void;
}

const EarlyAccessContext = createContext<EarlyAccessContextType | null>(null);

export const useEarlyAccess = () => {
  const ctx = useContext(EarlyAccessContext);
  if (!ctx) throw new Error("useEarlyAccess must be used within EarlyAccessProvider");
  return ctx;
};

export const EarlyAccessProvider = ({ children }: { children: ReactNode }) => {
  const [open, setOpen] = useState(false);
  const [waitlistCount, setWaitlistCount] = useState<number | null>(null);

  useEffect(() => {
    fetch("/api/v1/waitlist/count")
      .then((res) => res.json())
      .then((data: { count: number }) => {
        setWaitlistCount(data.count);
      })
      .catch(() => {});
  }, []);

  const openDialog = () => setOpen(true);
  const incrementCount = () => setWaitlistCount((prev) => (prev ?? 0) + 1);

  return (
    <EarlyAccessContext.Provider value={{ openDialog, waitlistCount, incrementCount }}>
      {children}
      <EmailDialog open={open} onOpenChange={setOpen} onSubmitSuccess={incrementCount} />
    </EarlyAccessContext.Provider>
  );
};
