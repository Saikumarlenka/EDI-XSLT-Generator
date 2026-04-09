export const formatDate = (iso) =>
  iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—";

export const durationSecs = (start, end) =>
  start && end ? Math.round((new Date(end) - new Date(start)) / 1000) : null;

export const truncate = (str, n = 100) =>
  str && str.length > n ? str.slice(0, n) + "…" : str || "";

export const copyText = async (text) => {
  try { await navigator.clipboard.writeText(text); return true; }
  catch { return false; }
};

// Colors for each job status — used by StatusBadge
export const STATUS_META = {
  pending:    { label: "Pending",    bg: "#2d2d1a", color: "#d4a017", dot: "#d4a017" },
  processing: { label: "Processing", bg: "#1a2535", color: "#60a5fa", dot: "#60a5fa" },
  retrying:   { label: "Retrying",   bg: "#2a1f35", color: "#c084fc", dot: "#c084fc" },
  completed:  { label: "Completed",  bg: "#1a2e1a", color: "#4ade80", dot: "#4ade80" },
  failed:     { label: "Failed",     bg: "#2e1a1a", color: "#f87171", dot: "#f87171" },
};

export const TX_LABELS = {
  "210": "EDI 210 — Freight Invoice",
  "214": "EDI 214 — Shipment Status",
  "990": "EDI 990 — Response to Tender",
};
