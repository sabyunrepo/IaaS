import { Button } from "@/components/ui/button";
import { useEarlyAccess } from "@/contexts/EarlyAccessContext";

const links = [
  { label: "Problem", href: "#problem" },
  { label: "Solution", href: "#solution" },
  { label: "How It Works", href: "#how" },
  { label: "Impact", href: "#impact" },
];

export const Navbar = () => {
  const { openDialog } = useEarlyAccess();
  return (
    <header className="fixed top-0 inset-x-0 z-50 backdrop-blur-md bg-background/70 border-b border-border/60">
      <nav className="container flex items-center justify-between h-16">
        <a href="#" className="font-bold tracking-[0.2em] text-foreground">
          JITTDA
        </a>
        <ul className="hidden md:flex items-center gap-8 text-sm text-muted-foreground">
          {links.map((l) => (
            <li key={l.href}>
              <a href={l.href} className="hover:text-foreground transition-colors">
                {l.label}
              </a>
            </li>
          ))}
        </ul>
        <Button variant="default" size="sm" className="font-medium" onClick={openDialog}>
          Request Early Access
        </Button>
      </nav>
    </header>
  );
};
