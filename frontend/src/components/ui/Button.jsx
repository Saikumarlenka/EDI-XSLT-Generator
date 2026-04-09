import Spinner from "./Spinner";

const VARIANTS = {
  primary:  { bg:"#4f46e5", hover:"#4338ca", color:"#fff",     border:"transparent" },
  secondary:{ bg:"#1e2130", hover:"#252a3d", color:"#94a3b8",  border:"#2d3148"     },
  danger:   { bg:"#2e1a1a", hover:"#3d2020", color:"#f87171",  border:"#4a1a1a"     },
};

export default function Button({
  children, onClick, type = "button",
  variant = "primary", loading = false,
  disabled = false, fullWidth = false,
  style = {},
}) {
  const v = VARIANTS[variant] || VARIANTS.primary;
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled || loading}
      style={{
        display:"inline-flex", alignItems:"center", justifyContent:"center",
        gap:8, padding:"9px 18px", borderRadius:8,
        border:`1px solid ${v.border}`,
        background: v.bg, color: v.color,
        fontSize:13, fontWeight:500, cursor: disabled || loading ? "not-allowed" : "pointer",
        opacity: disabled ? 0.5 : 1,
        width: fullWidth ? "100%" : "auto",
        transition:"background 0.15s",
        ...style,
      }}
      onMouseEnter={(e) => { if (!disabled && !loading) e.target.style.background = v.hover; }}
      onMouseLeave={(e) => { e.target.style.background = v.bg; }}
    >
      {loading && <Spinner size={14} color={v.color} />}
      {children}
    </button>
  );
}
