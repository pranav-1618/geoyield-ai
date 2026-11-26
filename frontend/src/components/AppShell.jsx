import { useEffect, useMemo, useRef, useState } from "react";
import { NavLink, Link, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import {
  LayoutDashboard,
  Sprout,
  TrendingUp,
  Stethoscope,
  FlaskConical,
  IndianRupee,
  Landmark,
  History as HistoryIcon,
  Info,
  Home,
  Search,
  Sun,
  Moon,
  Menu,
  X,
  PanelLeftClose,
  PanelLeftOpen,
  User,
  Download,
  RefreshCw,
  ChevronRight,
  Globe,
  Database,
} from "lucide-react";
import Logo from "./Logo.jsx";
import Footer from "./Footer.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";
import { LANGS } from "../i18n/translations.js";
import { useTheme } from "../context/ThemeContext.jsx";
import { api, BASE } from "../services/api.js";
import { REGION_TELEMETRY } from "../data/mockTelemetry.js";
import { cn } from "../lib/utils.js";

const NAV_GROUPS = [
  {
    labelKey: "nav.groupCore",
    items: [
      { to: "/", key: "nav.landing", icon: Home },
      { to: "/dashboard", key: "nav.dashboard", icon: LayoutDashboard },
    ],
  },
  {
    labelKey: "nav.groupTools",
    items: [
      { to: "/crop-recommendation", key: "nav.crop", icon: Sprout },
      { to: "/yield-prediction", key: "nav.yield", icon: TrendingUp },
      { to: "/crop-health", key: "nav.health", icon: Stethoscope },
      { to: "/fertilizer", key: "nav.fertilizer", icon: FlaskConical },
    ],
  },
  {
    labelKey: "nav.groupEcon",
    items: [
      { to: "/profit", key: "nav.profit", icon: IndianRupee },
      { to: "/schemes", key: "nav.schemes", icon: Landmark },
    ],
  },
  {
    labelKey: "nav.groupSystem",
    items: [
      { to: "/data-coverage", key: "nav.coverage", icon: Database },
      { to: "/history", key: "nav.history", icon: HistoryIcon },
      { to: "/about", key: "nav.about", icon: Info },
    ],
  },
];

const ALL_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

export default function AppShell({ children }) {
  const { t, lang, setLang } = useLang();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [search, setSearch] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const searchRef = useRef(null);

  const [backendOnline, setBackendOnline] = useState(null);
  const [checkingStatus, setCheckingStatus] = useState(false);

  async function checkBackend() {
    setCheckingStatus(true);
    try {
      await api.status();
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
    } finally {
      setCheckingStatus(false);
    }
  }

  useEffect(() => {
    checkBackend();
  }, []);

  useEffect(() => {
    setMobileOpen(false);
    setSearchOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    function onKeyDown(e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
        setSearchOpen(true);
      } else if (e.key === "Escape") {
        setSearchOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const searchResults = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return [];
    const navHits = ALL_ITEMS.filter((item) => t(item.key).toLowerCase().includes(q)).map((item) => ({
      type: "route",
      id: item.to,
      title: t(item.key),
      subtitle: item.to,
      onSelect: () => navigate(item.to),
    }));
    const regionHits = REGION_TELEMETRY.filter(
      (r) =>
        r.district.toLowerCase().includes(q) ||
        r.state.toLowerCase().includes(q) ||
        r.primaryCrop.toLowerCase().includes(q)
    )
      .slice(0, 5)
      .map((r) => ({
        type: "region",
        id: r.id,
        title: `${r.district}, ${r.state}`,
        subtitle: `${r.primaryCrop} · ${r.predictedYieldHa.toFixed(2)} t/ha`,
        onSelect: () =>
          navigate("/yield-prediction", {
            state: {
              prefill: {
                state: r.state,
                district: r.district,
                crop: r.primaryCrop,
                season: r.season,
                soil_type: r.soilType,
              },
            },
          }),
      }));
    return [...navHits, ...regionHits].slice(0, 8);
  }, [search, t, navigate]);

  const activeNavItem = ALL_ITEMS.find((i) => i.to === location.pathname);

  function SidebarBody({ compact = false }) {
    return (
      <div className="flex h-full flex-col justify-between">
        <div>
          {/* Brand */}
          <div className={cn("flex h-16 items-center border-b px-4", compact ? "justify-center" : "justify-between")}>
            <Link to="/" className="flex items-center gap-2.5 font-bold tracking-tight text-foreground">
              <Logo size={34} />
              {!compact && (
                <div className="flex flex-col leading-none">
                  <span className="text-base font-extrabold">
                    GeoYield <span className="text-primary">AI</span>
                  </span>
                  <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
                    Agri-Intelligence
                  </span>
                </div>
              )}
            </Link>
          </div>

          {/* Nav Groups */}
          <nav className="space-y-5 p-3" aria-label="Main navigation">
            {NAV_GROUPS.map((group) => (
              <div key={group.labelKey} className="space-y-1">
                {!compact && (
                  <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground/80">
                    {t(group.labelKey)}
                  </div>
                )}
                {group.items.map(({ to, key, icon: Icon }) => (
                  <NavLink
                    key={to}
                    to={to}
                    title={compact ? t(key) : undefined}
                    className={({ isActive }) =>
                      cn(
                        "group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all",
                        compact && "justify-center px-2",
                        isActive
                          ? "bg-primary text-primary-foreground shadow-sm"
                          : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                      )
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    {!compact && <span className="truncate">{t(key)}</span>}
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
        </div>

        {/* Backend Status Footer */}
        <div className="border-t p-3">
          <div
            className={cn(
              "flex items-center rounded-xl border bg-secondary/45 px-3 py-2.5 text-xs",
              compact ? "justify-center px-2" : "justify-between gap-2"
            )}
          >
            <div className="flex items-center gap-2 min-w-0">
              <span
                className={cn(
                  "h-2.5 w-2.5 shrink-0 rounded-full",
                  backendOnline === true
                    ? "bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.7)]"
                    : backendOnline === false
                    ? "bg-amber-500"
                    : "bg-muted-foreground animate-pulse"
                )}
              />
              {!compact && (
                <span className="truncate font-medium text-foreground">
                  {backendOnline === true
                    ? t("nav.backendOnline")
                    : backendOnline === false
                    ? t("nav.backendOffline")
                    : t("dash.checking")}
                </span>
              )}
            </div>
            {!compact && (
              <button
                type="button"
                onClick={checkBackend}
                disabled={checkingStatus}
                className="rounded-md p-1 text-muted-foreground transition hover:bg-card hover:text-foreground"
                aria-label="Refresh backend status"
              >
                <RefreshCw className={cn("h-3.5 w-3.5", checkingStatus && "animate-spin")} />
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 border-r bg-card/95 backdrop-blur-sm transition-all duration-200 lg:block",
          collapsed ? "w-[76px]" : "w-[260px]"
        )}
      >
        <SidebarBody compact={collapsed} />
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-[90] flex lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileOpen(false)}
              className="fixed inset-0 bg-black/50 backdrop-blur-sm"
            />
            <motion.aside
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ type: "spring", stiffness: 360, damping: 32 }}
              className="relative z-10 flex h-full w-[270px] flex-col border-r bg-card shadow-2xl"
            >
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="absolute right-3 top-4 rounded-lg p-1.5 text-muted-foreground hover:bg-accent"
                aria-label="Close navigation menu"
              >
                <X className="h-5 w-5" />
              </button>
              <SidebarBody />
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Main Content Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Navbar */}
        <header className="sticky top-0 z-40 border-b bg-card/85 backdrop-blur-md">
          <div className="mx-auto flex h-16 max-w-[1320px] items-center justify-between gap-3 px-4 sm:px-6">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="inline-flex h-9 w-9 items-center justify-center rounded-xl border bg-background text-foreground hover:bg-accent lg:hidden"
                aria-label="Open navigation menu"
              >
                <Menu className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCollapsed((c) => !c)}
                className="hidden h-9 w-9 items-center justify-center rounded-xl border bg-background text-muted-foreground hover:bg-accent hover:text-foreground lg:inline-flex"
                aria-label="Toggle sidebar"
              >
                {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
              </button>

              <Link to="/" className="flex items-center gap-2 font-bold lg:hidden">
                <Logo size={28} />
                <span className="text-sm sm:text-base">
                  GeoYield <span className="text-primary">AI</span>
                </span>
              </Link>

              {activeNavItem && (
                <div className="hidden items-center gap-1.5 text-sm text-muted-foreground md:flex">
                  <span>GeoYield</span>
                  <ChevronRight className="h-3.5 w-3.5" />
                  <span className="font-semibold text-foreground">{t(activeNavItem.key)}</span>
                </div>
              )}
            </div>

            {/* Search Input */}
            <div className="relative hidden flex-1 max-w-md sm:block">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <input
                ref={searchRef}
                type="search"
                value={search}
                onFocus={() => setSearchOpen(true)}
                onBlur={() => setTimeout(() => setSearchOpen(false), 180)}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setSearchOpen(true);
                }}
                placeholder={t("nav.searchPlaceholder")}
                aria-label={t("nav.searchPlaceholder")}
                className="h-9 w-full rounded-xl border border-input bg-background/80 pl-9 pr-14 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              />
              <kbd className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 rounded border bg-muted px-1.5 py-0.5 text-[10px] font-semibold text-muted-foreground">
                Ctrl K
              </kbd>

              {searchOpen && search.trim() && (
                <div className="absolute left-0 right-0 top-11 z-50 overflow-hidden rounded-xl border bg-card p-1.5 shadow-xl">
                  {searchResults.length === 0 ? (
                    <div className="px-3 py-2.5 text-xs text-muted-foreground">{t("common.noRows")}</div>
                  ) : (
                    searchResults.map((hit) => (
                      <button
                        key={hit.id}
                        type="button"
                        onMouseDown={(e) => {
                          e.preventDefault();
                          hit.onSelect();
                          setSearch("");
                          setSearchOpen(false);
                        }}
                        className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-accent"
                      >
                        <span className="font-medium text-foreground">{hit.title}</span>
                        <span className="text-xs text-muted-foreground">{hit.subtitle}</span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>

            {/* Right Controls: Language, Theme, User Menu */}
            <div className="flex items-center gap-2">
              <div
                className="inline-flex items-center rounded-xl border bg-secondary/60 p-0.5"
                role="group"
                aria-label="Language"
              >
                {LANGS.map(([code, label]) => (
                  <button
                    key={code}
                    type="button"
                    onClick={() => setLang(code)}
                    className={cn(
                      "rounded-lg px-2 py-1 text-xs font-semibold transition",
                      lang === code
                        ? "bg-primary text-primary-foreground shadow-sm"
                        : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={toggleTheme}
                className="inline-flex h-9 w-9 items-center justify-center rounded-xl border bg-background text-foreground transition hover:bg-accent"
                aria-label={theme === "dark" ? t("nav.themeLight") : t("nav.themeDark")}
                title={theme === "dark" ? t("nav.themeLight") : t("nav.themeDark")}
              >
                {theme === "dark" ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
              </button>

              <DropdownMenu.Root>
                <DropdownMenu.Trigger asChild>
                  <button
                    type="button"
                    className="inline-flex h-9 items-center gap-2 rounded-xl border bg-background px-2.5 text-xs font-semibold text-foreground transition hover:bg-accent"
                    aria-label="Workspace menu"
                  >
                    <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-primary/15 text-primary">
                      <User className="h-3.5 w-3.5" />
                    </span>
                    <span className="hidden md:inline">AgriDesk</span>
                  </button>
                </DropdownMenu.Trigger>
                <DropdownMenu.Portal>
                  <DropdownMenu.Content
                    align="end"
                    sideOffset={8}
                    className="z-[90] min-w-[220px] rounded-xl border bg-card p-1.5 text-sm shadow-xl"
                  >
                    <div className="px-2.5 py-2">
                      <div className="font-semibold text-foreground">GeoYield Workspace</div>
                      <div className="text-xs text-muted-foreground">{t("nav.workspaceRole")}</div>
                    </div>
                    <DropdownMenu.Separator className="my-1 h-px bg-border" />
                    <DropdownMenu.Item
                      onSelect={() => navigate("/dashboard")}
                      className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium outline-none hover:bg-accent"
                    >
                      <LayoutDashboard className="h-3.5 w-3.5 text-primary" />
                      {t("nav.dashboard")}
                    </DropdownMenu.Item>
                    <DropdownMenu.Item
                      onSelect={() => navigate("/history")}
                      className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium outline-none hover:bg-accent"
                    >
                      <HistoryIcon className="h-3.5 w-3.5 text-primary" />
                      {t("nav.history")}
                    </DropdownMenu.Item>
                    <DropdownMenu.Item
                      onSelect={toggleTheme}
                      className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium outline-none hover:bg-accent"
                    >
                      {theme === "dark" ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5" />}
                      {theme === "dark" ? t("nav.themeLight") : t("nav.themeDark")}
                    </DropdownMenu.Item>
                    <DropdownMenu.Item
                      onSelect={() => {
                        const next = lang === "en" ? "hi" : lang === "hi" ? "te" : "en";
                        setLang(next);
                      }}
                      className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium outline-none hover:bg-accent"
                    >
                      <Globe className="h-3.5 w-3.5 text-sky-500" />
                      Switch Language ({lang.toUpperCase()})
                    </DropdownMenu.Item>
                    <DropdownMenu.Separator className="my-1 h-px bg-border" />
                    <DropdownMenu.Item asChild>
                      <a
                        href={`${BASE}/api/feedback/export`}
                        target="_blank"
                        rel="noreferrer"
                        className="flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium outline-none hover:bg-accent"
                      >
                        <Download className="h-3.5 w-3.5 text-emerald-600" />
                        {t("nav.exportFeedback")}
                      </a>
                    </DropdownMenu.Item>
                  </DropdownMenu.Content>
                </DropdownMenu.Portal>
              </DropdownMenu.Root>
            </div>
          </div>
        </header>

        <main className="flex-1">{children}</main>
        <Footer />
      </div>
    </div>
  );
}
