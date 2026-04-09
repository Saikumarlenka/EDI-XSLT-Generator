import { Outlet, NavLink } from "react-router-dom";
import { Wand2, History, Library } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { getHealth } from "@/api/generate";

const NAV = [
  { to: "/generate", icon: Wand2,   label: "Generator" },
  { to: "/history",  icon: History,  label: "History"   },
  { to: "/library",  icon: Library,  label: "Library"   },
];

export default function AppLayout() {
  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 30_000,
    retry: false,
  });

  const services  = health?.services || {};
  const allOk     = Object.keys(services).length > 0 &&
                    Object.values(services).every((v) => v === "ok");

  return (
    <div style={{ display:"flex", height:"100vh", overflow:"hidden", background:"#0f1117" }}>

      {/* ── Sidebar ── */}
      <aside style={{
        width:220, flexShrink:0, display:"flex", flexDirection:"column",
        background:"#13161f", borderRight:"1px solid #1e2130",
      }}>
        {/* Brand */}
        <div style={{ padding:"24px 20px 20px", borderBottom:"1px solid #1e2130" }}>
          <div style={{ fontSize:15, fontWeight:600, color:"#e2e8f0", letterSpacing:"-0.3px" }}>
            XSLT Generator
          </div>
          <div style={{ fontSize:11, color:"#4b5563", marginTop:3 }}>
            EDI Mapping Tool
          </div>
        </div>

        {/* Nav links */}
        <nav style={{ padding:"14px 10px", flex:1 }}>
          {NAV.map(({ to, icon: Icon, label }) => (
            <NavLink key={to} to={to} style={({ isActive }) => ({
              display:"flex", alignItems:"center", gap:10,
              padding:"9px 12px", borderRadius:8,
              textDecoration:"none", fontSize:13, fontWeight:500,
              marginBottom:2, transition:"all 0.15s",
              background: isActive ? "#1e2130" : "transparent",
              color:      isActive ? "#818cf8" : "#6b7280",
            })}>
              <Icon size={15} />
              {label}
            </NavLink>
          ))}
        </nav>

        {/* Service status */}
        <div style={{
          padding:"14px 16px", borderTop:"1px solid #1e2130",
          display:"flex", alignItems:"center", gap:8,
        }}>
          <div style={{
            width:7, height:7, borderRadius:"50%",
            background: allOk ? "#4ade80" : health ? "#f87171" : "#6b7280",
            flexShrink:0,
          }} />
          <div style={{ fontSize:11, color:"#4b5563" }}>
            {!health       ? "Checking services…"
             : allOk       ? "All services online"
             : "Service issue detected"}
          </div>
        </div>
      </aside>

      {/* ── Main content ── */}
      <main style={{ flex:1, overflow:"auto" }}>
        <div style={{ padding:"32px 36px", maxWidth:1000, margin:"0 auto" }}>
          <Outlet />
        </div>
      </main>
    </div>
  );
}
