import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, ChevronDown, ChevronUp, Download } from "lucide-react";

import { listJobs, getJob } from "@/api/generate";
import { formatDate, durationSecs, truncate, TX_LABELS } from "@/utils/helpers";
import StatusBadge from "@/components/ui/StatusBadge";
import CodeBlock   from "@/components/ui/CodeBlock";
import Spinner     from "@/components/ui/Spinner";
import Button      from "@/components/ui/Button";

function JobRow({ job }) {
  const [expanded, setExpanded] = useState(false);

  // Fetch full job detail only when row is expanded
  const { data: detail, isFetching } = useQuery({
    queryKey: ["job", job.job_id],
    queryFn:  () => getJob(job.job_id),
    enabled:  expanded,
    staleTime: 10_000,
  });

  const handleDownload = () => {
    if (!detail?.generated_xslt) return;
    const blob = new Blob([detail.generated_xslt], { type:"application/xml" });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = `xslt_${job.transaction_type}_${String(job.job_id).slice(0,8)}.xslt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const dur = durationSecs(job.created_at, job.completed_at);

  return (
    <div style={{
      background:"#13161f", border:"1px solid #1e2130",
      borderRadius:10, marginBottom:10, overflow:"hidden",
    }}>
      {/* Row summary */}
      <div
        onClick={() => setExpanded((v) => !v)}
        style={{
          display:"grid",
          gridTemplateColumns:"auto 1fr auto auto auto auto",
          alignItems:"center", gap:16,
          padding:"14px 18px", cursor:"pointer",
        }}
        onMouseEnter={(e) => e.currentTarget.style.background = "#161a27"}
        onMouseLeave={(e) => e.currentTarget.style.background = "transparent"}
      >
        {/* Status */}
        <StatusBadge status={job.status} />

        {/* Requirement preview */}
        <div>
          <div style={{ fontSize:12, fontWeight:500, color:"#e2e8f0" }}>
            {job.requirement_filename || truncate(job.requirement_preview, 60) || "—"}
          </div>
          <div style={{ fontSize:11, color:"#4b5563", marginTop:2 }}>
            {TX_LABELS[job.transaction_type] || job.transaction_type} ·{" "}
            {formatDate(job.created_at)}
            {dur && ` · ${dur}s`}
            {job.retry_count > 0 && ` · ${job.retry_count} retries`}
          </div>
        </div>

        {/* Validation badge */}
        {job.validation_passed === true && (
          <span style={{
            fontSize:11, background:"#1a2e1a", color:"#4ade80",
            padding:"2px 8px", borderRadius:99,
          }}>
            ✓ Validated
          </span>
        )}
        {job.validation_passed === false && (
          <span style={{
            fontSize:11, background:"#2e1a1a", color:"#f87171",
            padding:"2px 8px", borderRadius:99,
          }}>
            ✗ Invalid
          </span>
        )}

        {/* Download */}
        {job.status === "completed" && (
          <button
            onClick={(e) => { e.stopPropagation(); handleDownload(); }}
            style={{
              background:"transparent", border:"1px solid #2d3148",
              borderRadius:6, padding:"4px 10px", color:"#94a3b8",
              fontSize:11, cursor:"pointer",
              display:"inline-flex", alignItems:"center", gap:4,
            }}
          >
            <Download size={11} /> .xslt
          </button>
        )}

        {/* Expand icon */}
        <div style={{ color:"#4b5563" }}>
          {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </div>
      </div>

      {/* Expanded detail */}
      {expanded && (
        <div style={{
          borderTop:"1px solid #1e2130",
          padding:"16px 18px",
          background:"#0f1117",
        }}>
          {isFetching && !detail && (
            <div style={{ textAlign:"center", padding:"20px", color:"#4b5563" }}>
              <Spinner size={18} />
            </div>
          )}

          {detail && (
            <div style={{ display:"flex", flexDirection:"column", gap:16 }}>
              {/* Extracted intent */}
              {detail.extracted_intent && (
                <div>
                  <div style={{ fontSize:12, color:"#6b7280", marginBottom:6, fontWeight:500 }}>
                    LLaMA 3 — Extracted Intent
                    {detail.rag_snippets_used != null && (
                      <span style={{ marginLeft:8, color:"#4b5563", fontWeight:400 }}>
                        · {detail.rag_snippets_used} RAG snippets used
                      </span>
                    )}
                  </div>
                  <CodeBlock
                    code={detail.extracted_intent}
                    language="json"
                    maxHeight={200}
                  />
                </div>
              )}

              {/* Validation error */}
              {detail.validation_error && (
                <div style={{
                  background:"#2e1a1a", border:"1px solid #4a1a1a",
                  borderRadius:8, padding:"12px 14px",
                }}>
                  <div style={{ fontSize:12, color:"#f87171", fontWeight:500, marginBottom:6 }}>
                    Validation Error
                  </div>
                  <pre style={{
                    fontSize:11, color:"#fca5a5",
                    margin:0, whiteSpace:"pre-wrap", lineHeight:1.6,
                  }}>
                    {detail.validation_error}
                  </pre>
                </div>
              )}

              {/* Generated XSLT */}
              {detail.generated_xslt && (
                <div>
                  <div style={{ fontSize:12, color:"#6b7280", marginBottom:6, fontWeight:500 }}>
                    DeepSeek — Generated XSLT
                  </div>
                  <CodeBlock code={detail.generated_xslt} language="xslt" maxHeight={400} />
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function HistoryPage() {
  const qc = useQueryClient();

  const { data: jobs, isFetching } = useQuery({
    queryKey: ["jobs"],
    queryFn:  listJobs,
    refetchInterval: 10_000,   // auto-refresh so in-progress jobs update
  });

  return (
    <div>
      <div style={{ display:"flex", alignItems:"center", justifyContent:"space-between", marginBottom:24 }}>
        <div>
          <h1 style={{ fontSize:22, fontWeight:600, color:"#e2e8f0", marginBottom:4 }}>
            Generation History
          </h1>
          <p style={{ fontSize:13, color:"#6b7280" }}>
            All past and in-progress XSLT generation jobs
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => qc.invalidateQueries({ queryKey: ["jobs"] })}
          loading={isFetching}
        >
          <RefreshCw size={13} /> Refresh
        </Button>
      </div>

      {/* Stats bar */}
      {jobs && (
        <div style={{
          display:"flex", gap:12, marginBottom:20,
        }}>
          {[
            { label:"Total",     val: jobs.length,                           color:"#94a3b8" },
            { label:"Completed", val: jobs.filter((j) => j.status === "completed").length, color:"#4ade80" },
            { label:"Failed",    val: jobs.filter((j) => j.status === "failed").length,    color:"#f87171" },
            { label:"Running",   val: jobs.filter((j) => ["pending","processing","retrying"].includes(j.status)).length, color:"#60a5fa" },
          ].map(({ label, val, color }) => (
            <div key={label} style={{
              background:"#13161f", border:"1px solid #1e2130",
              borderRadius:8, padding:"10px 16px", minWidth:80,
            }}>
              <div style={{ fontSize:20, fontWeight:600, color }}>{val}</div>
              <div style={{ fontSize:11, color:"#4b5563", marginTop:2 }}>{label}</div>
            </div>
          ))}
        </div>
      )}

      {/* Job list */}
      {!jobs && isFetching && (
        <div style={{ textAlign:"center", padding:"48px", color:"#4b5563" }}>
          <Spinner size={24} />
        </div>
      )}

      {jobs && jobs.length === 0 && (
        <div style={{
          background:"#13161f", border:"1px solid #1e2130",
          borderRadius:12, padding:"48px", textAlign:"center",
          color:"#4b5563", fontSize:14,
        }}>
          No jobs yet. Go to the Generator page to create your first XSLT.
        </div>
      )}

      {jobs && jobs.map((job) => (
        <JobRow key={job.job_id} job={job} />
      ))}
    </div>
  );
}
