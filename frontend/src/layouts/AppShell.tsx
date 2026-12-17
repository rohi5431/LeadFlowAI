import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  LayoutDashboard,
  Menu,
  Search,
  Settings,
  ShieldAlert,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { SidebarStatusCard } from "../components/SidebarStatusCard";
import { useAsync } from "../hooks/useAsync";
import { apiClient } from "../services/api";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, exact: true },
  { to: "/leads", label: "Leads", icon: Users },
  { to: "/review", label: "Human Review", icon: ShieldAlert },
  { to: "/activities", label: "Activity Logs", icon: Activity },
  { to: "/evaluation", label: "Evaluation", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

const ROUTE_TITLES: Record<string, string> = {
  "/": "Overview",
  "/leads": "Lead Management",
  "/review": "Human Review Queue",
  "/activities": "Activity Logs",
  "/evaluation": "Evaluation & Prompt Benchmarks",
  "/settings": "Platform Settings",
};

export function AppShell({ children }: { children: ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [searchText, setSearchText] = useState("");
  const location = useLocation();
  const navigate = useNavigate();

  const { data: overview, reload: reloadOverview } = useAsync(
    () => apiClient.getOverview(),
    []
  );
  const { data: settings } = useAsync(() => apiClient.getSettings(), []);
  const { data: readiness } = useAsync(() => apiClient.getReadiness(), []);
  const pendingReviews = overview?.pending_human_reviews ?? 0;

  useEffect(() => {
    const handleRefresh = () => reloadOverview();
    window.addEventListener("leadflow:data-updated", handleRefresh);
    return () => {
      window.removeEventListener("leadflow:data-updated", handleRefresh);
    };
  }, [reloadOverview]);

  const currentTitle = location.pathname.startsWith("/leads/")
    ? "Lead Detail"
    : ROUTE_TITLES[location.pathname] ?? "LeadFlow AI";

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = searchText.trim();
    navigate(cleaned ? `/leads?search=${encodeURIComponent(cleaned)}` : "/leads");
  };

  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
      {/* Mobile overlay */}
      {sidebarOpen ? (
        <div
          className="fixed inset-0 z-30 bg-black/25 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      ) : null}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-[var(--border)] bg-[var(--sidebar)] transition-transform duration-200 lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-[var(--border)] px-5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--primary)] text-white shadow-xs">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <span className="text-sm font-semibold tracking-tight text-[var(--foreground)]">
                LeadFlow AI
              </span>
              <span className="block text-[11px] text-[var(--secondary-text)]">
                Automation Console
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded-md p-1 text-[var(--secondary-text)] hover:bg-white lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.exact}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                      : "text-[var(--secondary-text)] hover:bg-white hover:text-[var(--foreground)]"
                  }`
                }
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  {item.label}
                </span>
                {item.to === "/review" && pendingReviews > 0 ? (
                  <span className="rounded-full bg-[#FEF2F2] px-2 py-0.5 text-[11px] font-semibold text-[#B91C1C]">
                    {pendingReviews}
                  </span>
                ) : null}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-[var(--border)] p-3.5">
          <SidebarStatusCard
            overview={overview}
            settings={settings}
            readiness={readiness}
            onNavigate={() => setSidebarOpen(false)}
          />
        </div>
      </aside>

      {/* Main Content */}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--surface)]/95 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg border border-[var(--border)] p-2 text-[var(--secondary-text)] hover:bg-[var(--background)] lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <h1 className="text-lg font-semibold tracking-tight text-[var(--foreground)] sm:text-xl">
              {currentTitle}
            </h1>
          </div>

          <div className="flex items-center gap-3">
            <form onSubmit={handleSearch} className="hidden sm:block">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--secondary-text)]" />
                <input
                  type="search"
                  value={searchText}
                  onChange={(e) => setSearchText(e.target.value)}
                  placeholder="Search leads or company..."
                  className="w-56 rounded-lg border border-[var(--border)] bg-[var(--background)] py-1.5 pl-9 pr-3 text-sm text-[var(--foreground)] placeholder:text-[var(--secondary-text)] focus:border-[var(--primary)] focus:bg-white focus:outline-none md:w-64"
                />
              </div>
            </form>

            <NavLink
              to="/review"
              aria-label="Pending human reviews"
              className="relative rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2 text-[var(--secondary-text)] hover:bg-[var(--background)] hover:text-[var(--foreground)]"
            >
              <Bell className="h-4 w-4" />
              {pendingReviews > 0 ? (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--primary)] px-1 text-[10px] font-semibold text-white">
                  {pendingReviews}
                </span>
              ) : null}
            </NavLink>

            <div className="flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1.5">
              <div className="flex h-6 w-6 items-center justify-center rounded-full bg-[var(--primary)] text-[11px] font-semibold text-white">
                OP
              </div>
              <span className="hidden text-xs font-medium text-[var(--foreground)] md:inline">
                AI Operator
              </span>
            </div>
          </div>
        </header>

        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
