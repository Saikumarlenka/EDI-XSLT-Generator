import { useState } from "react";
import { Copy, Check } from "lucide-react";
import { copyText } from "@/utils/helpers";
import toast from "react-hot-toast";

export default function CodeBlock({ code, language = "xml", maxHeight = 480 }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    const ok = await copyText(code);
    if (ok) {
      setCopied(true);
      toast.success("Copied to clipboard");
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div style={{
      position:"relative", borderRadius:10,
      border:"1px solid #1e2130", background:"#0d0f17",
      overflow:"hidden",
    }}>
      {/* Header bar */}
      <div style={{
        display:"flex", alignItems:"center", justifyContent:"space-between",
        padding:"8px 14px", borderBottom:"1px solid #1e2130",
        background:"#13161f",
      }}>
        <span style={{ fontSize:11, color:"#4b5563", fontFamily:"monospace" }}>
          {language.toUpperCase()}
        </span>
        <button
          onClick={handleCopy}
          style={{
            display:"flex", alignItems:"center", gap:5,
            background:"transparent", border:"1px solid #2d3148",
            borderRadius:6, padding:"4px 10px",
            color: copied ? "#4ade80" : "#94a3b8",
            fontSize:11, cursor:"pointer",
          }}
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
          {copied ? "Copied!" : "Copy"}
        </button>
      </div>

      {/* Code content */}
      <pre style={{
        margin:0, padding:"16px",
        overflowX:"auto", overflowY:"auto",
        maxHeight, fontSize:12,
        lineHeight:1.7, color:"#c9d1d9",
        fontFamily:"'Fira Code', 'Cascadia Code', monospace",
        whiteSpace:"pre",
      }}>
        <code>{code}</code>
      </pre>
    </div>
  );
}
