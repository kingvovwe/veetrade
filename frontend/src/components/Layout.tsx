import HelpOutlineIcon from "@mui/icons-material/HelpOutline";
import InsightsIcon from "@mui/icons-material/Insights";
import LogoutIcon from "@mui/icons-material/Logout";
import ModelTrainingIcon from "@mui/icons-material/ModelTraining";
import SettingsIcon from "@mui/icons-material/Settings";
import SpaceDashboardIcon from "@mui/icons-material/SpaceDashboard";
import SsidChartIcon from "@mui/icons-material/SsidChart";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import NotificationBell from "./NotificationBell";

const NAV = [
  { to: "/", label: "Board", Icon: SpaceDashboardIcon },
  { to: "/signals", label: "Past ideas", Icon: SsidChartIcon },
  { to: "/performance", label: "Track record", Icon: InsightsIcon },
  { to: "/models", label: "AI models", Icon: ModelTrainingIcon },
  { to: "/settings", label: "Settings", Icon: SettingsIcon },
  { to: "/guide", label: "How it works", Icon: HelpOutlineIcon },
];

export default function Layout() {
  const { user, logout } = useAuth();
  return (
    <div className="min-h-screen md:grid md:grid-cols-[216px_1fr]">
      <aside className="bg-ink text-white md:sticky md:top-0 md:h-screen flex md:flex-col items-center md:items-stretch gap-1 px-3 py-2 md:py-5 overflow-x-auto">
        <div className="hidden md:block px-3 pb-6">
          <p className="text-lg font-semibold tracking-tight">Signal Desk</p>
          <p className="text-xs text-[#9fb0d3]">Trade ideas only. It never places trades.</p>
        </div>
        <nav className="flex md:flex-col gap-1 flex-1" aria-label="Main">
          {NAV.map(({ to, label, Icon }) => (
            <NavLink key={to} to={to} end={to === "/"}
              className={({ isActive }) => `flex items-center gap-3 px-3 h-10 rounded-md text-sm whitespace-nowrap transition-colors ${isActive ? "bg-white/15 font-medium" : "text-[#c5d0e8] hover:bg-white/10"}`}>
              <Icon fontSize="small" /> {label}
            </NavLink>
          ))}
        </nav>
        <button onClick={logout} className="flex items-center gap-3 px-3 h-10 rounded-md text-sm text-[#c5d0e8] hover:bg-white/10 whitespace-nowrap">
          <LogoutIcon fontSize="small" /> <span className="hidden md:inline">Sign out ({user?.username})</span>
        </button>
      </aside>
      <main className="min-w-0">
        <header className="flex items-center justify-between px-4 md:px-8 h-14 border-b border-line bg-white/70 backdrop-blur sticky top-0 z-20">
          <p className="muted">{user?.is_guest ? "Guest view: read-only" : `Signed in as ${user?.username}`}</p>
          <NotificationBell />
        </header>
        <div className="p-4 md:p-8 max-w-6xl"><Outlet /></div>
      </main>
    </div>
  );
}
