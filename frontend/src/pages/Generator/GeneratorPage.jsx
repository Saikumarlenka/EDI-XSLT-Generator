import { useState, useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Upload, FileText, X, Download } from "lucide-react";
import toast from "react-hot-toast";

import { generateFromText, generateFromFile } from "@/api/generate";
import { useJobStore } from "@/store/jobStore";
import { useJobPoller } from "@/hooks/useJobPoller";
import { TX_LABELS, formatDate, durationSecs, copyText } from "@/utils/helpers";
import StatusBadge from "@/components/ui/StatusBadge";
import CodeBlock   from "@/components/ui/CodeBlock";
import Spinner     from "@/components/ui/Spinner";
import Button      from "@/components/ui/Button";

const TX_OPTIONS = Object.entries(TX_LABELS);

// ── small helpers ─────────────────────────────────────────
const card = (extra = {}) => ({
  background:"#13161f", border:"1px solid #1e2130",
  borderRadius:12, padding:"24px",
  ...extra,
});
const label = { fontSize:12, color:"#6b7280", marginBottom:6, display:"block", fontWeight:500 };
const input = {
  width:"100%", background:"#0f1117", border:"1px solid #2d3148",
  borderRadius:8, padding:"10px 14px", color:"#e2e8f0",
  fontSize:13, outline:"none", boxSizing:"border-box",
};

// ── Pipeline stage display ────────────────────────────────
function PipelineStages({ job }) {
  const stages = [
    {
      key:"intent",
      label:"Stage 1 — LLaMA 3: Intent Extraction",
      done: !!job?.extracted_intent,
      detail: job?.extracted_intent
        ? `${job.rag_snippets_used ?? 0} segments extracted`
        : null,
    },
    {
      key:"rag",
      label:"Stage 2 — ChromaDB: RAG Retrieval",
      done: job?.rag_snippets_used != null,
      detail: job?.rag_snippets_used != null
        ? `${job.rag_snippets_used} similar snippets retrieved`
        : null,
    },
    {
      key:"generate",
      label:"Stage 3 — DeepSeek-Coder: XSLT Generation",
      done: !!job?.generated_xslt,
      detail: job?.retry_count > 0 ? `${job.retry_count} retry attempt(s)` : null,
    },
    {
      key:"validate",
      label:"Stage 4 — lxml Validator",
      done: job?.validation_passed != null,
      detail: job?.validation_passed === true
        ? "Validation passed"
        : job?.validation_passed === false
        ? "Validation failed — see error below"
        : null,
    },
  ];

  const isActive = (i) => {
    const doneCount = stages.filter((s) => s.done).length;
    return i === doneCount && !["completed","failed"].includes(job?.status);
  };

  return (
    <div style={{ marginBottom:24 }}>
      {stages.map((s, i) => (
        <div key={s.key} style={{
          display:"flex", alignItems:"flex-start", gap:12,
          marginBottom:12,
        }}>
          {/* indicator */}
          <div style={{
            width:22, height:22, borderRadius:"50%", flexShrink:0, marginTop:1,
            display:"flex", alignItems:"center", justifyContent:"center",
            background: s.done ? "#1a2e1a" : isActive(i) ? "#1a2535" : "#1e2130",
            border: `1px solid ${s.done ? "#4ade80" : isActive(i) ? "#60a5fa" : "#2d3148"}`,
          }}>
            {s.done
              ? <span style={{ fontSize:11, color:"#4ade80" }}>✓</span>
              : isActive(i)
              ? <Spinner size={12} color="#60a5fa" />
              : <span style={{ fontSize:11, color:"#374151" }}>{i+1}</span>
            }
          </div>
          {/* text */}
          <div>
            <div style={{ fontSize:13, color: s.done ? "#e2e8f0" : isActive(i) ? "#60a5fa" : "#4b5563", fontWeight:500 }}>
              {s.label}
            </div>
            {s.detail && (
              <div style={{ fontSize:11, color:"#4b5563", marginTop:2 }}>{s.detail}</div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

// ── Main page component ───────────────────────────────────
export default function GeneratorPage() {
  const qc = useQueryClient();
  const fileRef = useRef();

  const [mode, setMode]         = useState("text");   // "text" | "file"
  const [reqText, setReqText]   = useState("");
  const [txType, setTxType]     = useState("210");
  const [file, setFile]         = useState(null);

  const { activeJobId, activeJob, isPolling, setActiveJobId, clearActiveJob } = useJobStore();

  // Poll the active job
  useJobPoller(activeJobId);

  // Text mutation
  const textMut = useMutation({
    mutationFn: generateFromText,
    onSuccess: (data) => {
      setActiveJobId(data.job_id);
      toast.success("Generation job queued!");
    },
  });

  // File mutation
  const fileMut = useMutation({
    mutationFn: ({ f, tx }) => generateFromFile(f, tx),
    onSuccess: (data) => {
      setActiveJobId(data.job_id);
      toast.success("File uploaded — generation queued!");
    },
  });

  const isSubmitting = textMut.isPending || fileMut.isPending;

  const handleSubmit = () => {
    if (mode === "text") {
      if (!reqText.trim() || reqText.trim().length < 10) {
        return toast.error("Please enter at least 10 characters of requirement text.");
      }
      textMut.mutate({ requirement_text: reqText, transaction_type: txType });
    } else {
      if (!file) return toast.error("Please select a file.");
      fileMut.mutate({ f: file, tx: txType });
    }
  };

  const handleDownload = () => {
    if (!activeJob?.generated_xslt) return;
    const blob = new Blob([activeJob.generated_xslt], { type:"application/xml" });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = `generated_${txType}_${activeJob.job_id?.slice(0,8)}.xslt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleNewJob = () => {
    clearActiveJob();
    qc.removeQueries({ queryKey: ["job"] });
    setReqText("");
    setFile(null);
  };

  const dur = activeJob
    ? durationSecs(activeJob.created_at, activeJob.completed_at || new Date().toISOString())
    : null;

  return (
    <div>
      {/* ── Page header ── */}
      <div style={{ marginBottom:28 }}>
        <h1 style={{ fontSize:22, fontWeight:600, color:"#e2e8f0", marginBottom:4 }}>
          XSLT Generator
        </h1>
        <p style={{ fontSize:13, color:"#6b7280" }}>
          Upload a requirement document → LLaMA 3 extracts intent → ChromaDB retrieves examples →
          DeepSeek generates XSLT → lxml validates
        </p>
      </div>

      <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:24, alignItems:"start" }}>

        {/* ── Left: Input form ── */}
        <div style={card()}>
          <div style={{ fontSize:14, fontWeight:600, color:"#e2e8f0", marginBottom:20 }}>
            Requirement Input
          </div>

          {/* Mode toggle */}
          <div style={{
            display:"flex", background:"#0f1117",
            borderRadius:8, padding:3, marginBottom:20,
            border:"1px solid #2d3148",
          }}>
            {[["text","Type / Paste Text"], ["file","Upload File"]].map(([m, lbl]) => (
              <button key={m} onClick={() => setMode(m)} style={{
                flex:1, padding:"7px", borderRadius:6,
                border:"none", cursor:"pointer", fontSize:12, fontWeight:500,
                background: mode === m ? "#4f46e5" : "transparent",
                color:      mode === m ? "#fff"    : "#6b7280",
                transition:"all 0.15s",
              }}>
                {lbl}
              </button>
            ))}
          </div>

          {/* Transaction type */}
          <div style={{ marginBottom:16 }}>
            <span style={label}>Transaction Type</span>
            <select
              value={txType}
              onChange={(e) => setTxType(e.target.value)}
              style={{ ...input, cursor:"pointer" }}
            >
              {TX_OPTIONS.map(([v, l]) => (
                <option key={v} value={v}>{l}</option>
              ))}
            </select>
          </div>

          {/* Text input */}
          {mode === "text" && (
            <div style={{ marginBottom:20 }}>
              <span style={label}>Requirement Description</span>
              <textarea
                value={reqText}
                onChange={(e) => setReqText(e.target.value)}
                placeholder="Describe the EDI mapping requirement...&#10;e.g. Map B3 segment Date field to ShipmentDate in the canonical schema. Use N9 with qualifier PO for the purchase order reference."
                rows={8}
                style={{ ...input, resize:"vertical", lineHeight:1.6 }}
              />
              <div style={{ fontSize:11, color:"#374151", marginTop:4, textAlign:"right" }}>
                {reqText.length} chars
              </div>
            </div>
          )}

          {/* File input */}
          {mode === "file" && (
            <div style={{ marginBottom:20 }}>
              <span style={label}>Requirement Document (.docx, .pdf, .txt)</span>
              <div
                onClick={() => fileRef.current?.click()}
                style={{
                  border:"2px dashed #2d3148", borderRadius:10,
                  padding:"28px 20px", textAlign:"center",
                  cursor:"pointer", transition:"border-color 0.15s",
                  background: file ? "#0f1117" : "transparent",
                }}
                onMouseEnter={(e) => e.currentTarget.style.borderColor = "#4f46e5"}
                onMouseLeave={(e) => e.currentTarget.style.borderColor = "#2d3148"}
              >
                <input
                  ref={fileRef} type="file"
                  accept=".docx,.pdf,.txt"
                  style={{ display:"none" }}
                  onChange={(e) => setFile(e.target.files[0] || null)}
                />
                {file ? (
                  <div>
                    <FileText size={24} color="#818cf8" style={{ marginBottom:8 }} />
                    <div style={{ fontSize:13, color:"#e2e8f0", fontWeight:500 }}>{file.name}</div>
                    <div style={{ fontSize:11, color:"#4b5563", marginTop:4 }}>
                      {(file.size / 1024).toFixed(1)} KB
                    </div>
                    <button
                      onClick={(e) => { e.stopPropagation(); setFile(null); }}
                      style={{
                        marginTop:10, background:"transparent",
                        border:"1px solid #2d3148", borderRadius:6,
                        padding:"4px 12px", color:"#6b7280",
                        fontSize:11, cursor:"pointer",
                        display:"inline-flex", alignItems:"center", gap:4,
                      }}
                    >
                      <X size={11} /> Remove
                    </button>
                  </div>
                ) : (
                  <div>
                    <Upload size={24} color="#4b5563" style={{ marginBottom:8 }} />
                    <div style={{ fontSize:13, color:"#6b7280" }}>Click to select file</div>
                    <div style={{ fontSize:11, color:"#374151", marginTop:4 }}>
                      .docx, .pdf, or .txt
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Submit */}
          <Button
            onClick={handleSubmit}
            loading={isSubmitting || isPolling}
            disabled={isPolling}
            fullWidth
          >
            {isPolling ? "Generating…" : isSubmitting ? "Submitting…" : "Generate XSLT"}
          </Button>

          {activeJobId && (
            <Button
              variant="secondary"
              onClick={handleNewJob}
              fullWidth
              style={{ marginTop:8 }}
            >
              Start New Job
            </Button>
          )}
        </div>

        {/* ── Right: Pipeline progress + result ── */}
        <div>
          {!activeJobId ? (
            <div style={{
              ...card(),
              textAlign:"center", padding:"48px 24px",
              color:"#374151",
            }}>
              <div style={{ fontSize:40, marginBottom:12 }}>⚡</div>
              <div style={{ fontSize:14, color:"#6b7280" }}>
                Submit a requirement to start the pipeline
              </div>
            </div>
          ) : (
            <div style={card()}>
              {/* Job header */}
              <div style={{
                display:"flex", alignItems:"center",
                justifyContent:"space-between", marginBottom:20,
              }}>
                <div>
                  <div style={{ fontSize:14, fontWeight:600, color:"#e2e8f0" }}>
                    Job Progress
                  </div>
                  <div style={{ fontSize:11, color:"#4b5563", marginTop:2, fontFamily:"monospace" }}>
                    {activeJobId}
                  </div>
                </div>
                <div style={{ display:"flex", alignItems:"center", gap:8 }}>
                  {isPolling && <Spinner size={14} />}
                  {activeJob && <StatusBadge status={activeJob.status} />}
                </div>
              </div>

              {/* Pipeline stages */}
              {activeJob && <PipelineStages job={activeJob} />}

              {/* Timing */}
              {activeJob && (
                <div style={{
                  fontSize:11, color:"#374151", marginBottom:16,
                  display:"flex", gap:16,
                }}>
                  <span>Started: {formatDate(activeJob.created_at)}</span>
                  {dur && <span>Duration: {dur}s</span>}
                  {activeJob.retry_count > 0 && (
                    <span style={{ color:"#c084fc" }}>
                      Retries: {activeJob.retry_count}/3
                    </span>
                  )}
                </div>
              )}

              {/* Validation error */}
              {activeJob?.validation_error && activeJob.status === "failed" && (
                <div style={{
                  background:"#2e1a1a", border:"1px solid #4a1a1a",
                  borderRadius:8, padding:"12px 14px", marginBottom:16,
                }}>
                  <div style={{ fontSize:12, color:"#f87171", fontWeight:500, marginBottom:6 }}>
                    Validation Error
                  </div>
                  <pre style={{
                    fontSize:11, color:"#fca5a5", margin:0,
                    whiteSpace:"pre-wrap", lineHeight:1.6,
                  }}>
                    {activeJob.validation_error}
                  </pre>
                </div>
              )}

              {/* Generated XSLT */}
              {activeJob?.generated_xslt && (
                <div>
                  <div style={{
                    display:"flex", alignItems:"center",
                    justifyContent:"space-between", marginBottom:10,
                  }}>
                    <div style={{ fontSize:13, fontWeight:600, color:"#e2e8f0" }}>
                      Generated XSLT
                      {activeJob.status === "completed" && (
                        <span style={{
                          marginLeft:8, fontSize:11,
                          background:"#1a2e1a", color:"#4ade80",
                          padding:"2px 8px", borderRadius:99,
                        }}>
                          ✓ Validated
                        </span>
                      )}
                    </div>
                    <Button
                      variant="secondary"
                      onClick={handleDownload}
                      style={{ fontSize:11, padding:"5px 12px" }}
                    >
                      <Download size={12} /> Download
                    </Button>
                  </div>
                  <CodeBlock code={activeJob.generated_xslt} language="xslt" />
                </div>
              )}

              {/* Loading placeholder */}
              {isPolling && !activeJob?.generated_xslt && (
                <div style={{
                  background:"#0f1117", borderRadius:10,
                  border:"1px solid #1e2130", padding:"32px",
                  textAlign:"center", color:"#374151", fontSize:13,
                }}>
                  <Spinner size={28} style={{ marginBottom:12 }} />
                  <div style={{ marginTop:14 }}>Pipeline running…</div>
                  <div style={{ fontSize:11, marginTop:4 }}>This can take 1–3 minutes</div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
