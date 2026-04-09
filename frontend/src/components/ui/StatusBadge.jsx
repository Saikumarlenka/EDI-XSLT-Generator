import { STATUS_META } from "@/utils/helpers";

export default function StatusBadge({ status }) {
  const meta = STATUS_META[status] || { label: status, bg: "#1e2130", color: "#94a3b8", dot: "#94a3b8" };
  return (
    <span style={{
      display:"inline-flex", alignItems:"center", gap:5,
      padding:"3px 10px", borderRadius:99,
      background: meta.bg, color: meta.color,
      fontSize:11, fontWeight:500,
    }}>
      <span style={{
        width:5, height:5, borderRadius:"50%",
        background: meta.dot, flexShrink:0,
      }} />
      {meta.label}
    </span>
  );
}
