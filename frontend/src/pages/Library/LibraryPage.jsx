import { useState, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Upload, Trash2, Database } from "lucide-react";
import toast from "react-hot-toast";

import { listLibrary, getLibraryStats, uploadDocument, deleteDocument } from "@/api/library";
import { formatDate } from "@/utils/helpers";
import Spinner from "@/components/ui/Spinner";
import Button  from "@/components/ui/Button";

const DOC_TYPES = [
  { value:"sample_xslt",  label:"Sample XSLT",       hint:"An existing working XSLT mapping file — most valuable for RAG" },
  { value:"edi_schema",   label:"EDI Schema",         hint:"X12 EDI segment schema specification document" },
  { value:"canonical",    label:"Canonical Schema",   hint:"Target canonical schema definition" },
];

const TX_OPTIONS = [
  { value:"",    label:"General (all transactions)" },
  { value:"210", label:"210 — Freight Invoice"      },
  { value:"214", label:"214 — Shipment Status"      },
  { value:"990", label:"990 — Response to Tender"   },
];

const DOC_COLORS = {
  sample_xslt: { bg:"#1a2535", color:"#60a5fa" },
  edi_schema:  { bg:"#1a2e1a", color:"#4ade80" },
  canonical:   { bg:"#2a1f35", color:"#c084fc" },
};

export default function LibraryPage() {
  const qc      = useQueryClient();
  const fileRef = useRef();

  const [file,    setFile]    = useState(null);
  const [docType, setDocType] = useState("sample_xslt");
  const [txType,  setTxType]  = useState("");

  const { data: docs,  isFetching: loadingDocs }  = useQuery({ queryKey:["library"],      queryFn: listLibrary     });
  const { data: stats, isFetching: loadingStats }  = useQuery({ queryKey:["libraryStats"], queryFn: getLibraryStats });

  const uploadMut = useMutation({
    mutationFn: () => uploadDocument(file, docType, txType || undefined),
    onSuccess: (doc) => {
      toast.success(`'${doc.filename}' indexed — ${doc.chunk_count} chunks added to ChromaDB`);
      setFile(null);
      qc.invalidateQueries({ queryKey:["library"] });
      qc.invalidateQueries({ queryKey:["libraryStats"] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: deleteDocument,
    onSuccess: (_, docId) => {
      toast.success("Document removed from knowledge base");
      qc.invalidateQueries({ queryKey:["library"] });
      qc.invalidateQueries({ queryKey:["libraryStats"] });
    },
  });

  const handleDelete = (doc) => {
    if (!window.confirm(`Remove '${doc.filename}' from the knowledge base?`)) return;
    deleteMut.mutate(doc.id);
  };

  const selectedType = DOC_TYPES.find((d) => d.value === docType);

  return (
    <div>
      {/* Header */}
      <div style={{ marginBottom:24 }}>
        <h1 style={{ fontSize:22, fontWeight:600, color:"#e2e8f0", marginBottom:4 }}>
          Schema Library
        </h1>
        <p style={{ fontSize:13, color:"#6b7280" }}>
          Upload your existing XSLT files, EDI schemas, and canonical schemas.
          ChromaDB indexes them so DeepSeek can use them as examples during generation.
        </p>
      </div>

      {/* Stats */}
      <div style={{
        display:"flex", alignItems:"center", gap:10,
        background:"#13161f", border:"1px solid #1e2130",
        borderRadius:10, padding:"14px 18px", marginBottom:24,
      }}>
        <Database size={18} color="#818cf8" />
        <div style={{ fontSize:13, color:"#94a3b8" }}>
          <span style={{ color:"#e2e8f0", fontWeight:600 }}>
            {loadingStats ? "…" : stats?.total_chunks ?? 0}
          </span>{" "}
          total chunks indexed in ChromaDB
        </div>
        <div style={{ marginLeft:"auto", fontSize:11, color:"#374151" }}>
          {loadingDocs ? "" : `${docs?.length ?? 0} documents`}
        </div>
      </div>

      <div style={{ display:"grid", gridTemplateColumns:"380px 1fr", gap:24, alignItems:"start" }}>

        {/* ── Upload panel ── */}
        <div style={{
          background:"#13161f", border:"1px solid #1e2130",
          borderRadius:12, padding:"22px",
        }}>
          <div style={{ fontSize:14, fontWeight:600, color:"#e2e8f0", marginBottom:18 }}>
            Upload Document
          </div>

          {/* Doc type selector */}
          <div style={{ marginBottom:16 }}>
            <span style={{ fontSize:12, color:"#6b7280", marginBottom:6, display:"block", fontWeight:500 }}>
              Document Type
            </span>
            {DOC_TYPES.map((dt) => (
              <div
                key={dt.value}
                onClick={() => setDocType(dt.value)}
                style={{
                  padding:"10px 12px", borderRadius:8, marginBottom:6,
                  border:`1px solid ${docType === dt.value ? "#4f46e5" : "#2d3148"}`,
                  background: docType === dt.value ? "#1a1a35" : "transparent",
                  cursor:"pointer", transition:"all 0.15s",
                }}
              >
                <div style={{ fontSize:12, fontWeight:500, color: docType === dt.value ? "#818cf8" : "#94a3b8" }}>
                  {dt.label}
                </div>
                <div style={{ fontSize:11, color:"#4b5563", marginTop:2 }}>{dt.hint}</div>
              </div>
            ))}
          </div>

          {/* Transaction type */}
          <div style={{ marginBottom:16 }}>
            <span style={{ fontSize:12, color:"#6b7280", marginBottom:6, display:"block", fontWeight:500 }}>
              Transaction Type (optional)
            </span>
            <select
              value={txType}
              onChange={(e) => setTxType(e.target.value)}
              style={{
                width:"100%", background:"#0f1117",
                border:"1px solid #2d3148", borderRadius:8,
                padding:"9px 12px", color:"#e2e8f0",
                fontSize:12, outline:"none",
              }}
            >
              {TX_OPTIONS.map(({ value, label }) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </div>

          {/* File picker */}
          <div style={{ marginBottom:18 }}>
            <span style={{ fontSize:12, color:"#6b7280", marginBottom:6, display:"block", fontWeight:500 }}>
              File (.xslt, .xml, .docx, .txt, .pdf)
            </span>
            <div
              onClick={() => fileRef.current?.click()}
              style={{
                border:"2px dashed #2d3148", borderRadius:10,
                padding:"20px", textAlign:"center", cursor:"pointer",
                background: file ? "#0f1117" : "transparent",
              }}
              onMouseEnter={(e) => e.currentTarget.style.borderColor = "#4f46e5"}
              onMouseLeave={(e) => e.currentTarget.style.borderColor = "#2d3148"}
            >
              <input
                ref={fileRef} type="file"
                accept=".xslt,.xsl,.xml,.docx,.txt,.pdf"
                style={{ display:"none" }}
                onChange={(e) => setFile(e.target.files[0] || null)}
              />
              {file ? (
                <div>
                  <div style={{ fontSize:13, color:"#e2e8f0", fontWeight:500 }}>{file.name}</div>
                  <div style={{ fontSize:11, color:"#4b5563", marginTop:3 }}>
                    {(file.size / 1024).toFixed(1)} KB
                  </div>
                </div>
              ) : (
                <div>
                  <Upload size={20} color="#4b5563" style={{ marginBottom:6 }} />
                  <div style={{ fontSize:12, color:"#4b5563" }}>Click to select file</div>
                </div>
              )}
            </div>
          </div>

          <Button
            onClick={() => uploadMut.mutate()}
            loading={uploadMut.isPending}
            disabled={!file}
            fullWidth
          >
            Upload to Knowledge Base
          </Button>
        </div>

        {/* ── Documents table ── */}
        <div>
          {loadingDocs && !docs && (
            <div style={{ textAlign:"center", padding:"48px", color:"#4b5563" }}>
              <Spinner size={24} />
            </div>
          )}

          {docs && docs.length === 0 && (
            <div style={{
              background:"#13161f", border:"1px solid #1e2130",
              borderRadius:12, padding:"48px", textAlign:"center",
              color:"#4b5563", fontSize:14,
            }}>
              No documents yet. Upload your first sample XSLT to get started.
              <br />
              <span style={{ fontSize:12, marginTop:8, display:"block" }}>
                The more sample XSLTs you upload, the better the generated code will match your patterns.
              </span>
            </div>
          )}

          {docs && docs.map((doc) => {
            const clr = DOC_COLORS[doc.doc_type] || { bg:"#1e2130", color:"#94a3b8" };
            return (
              <div
                key={doc.id}
                style={{
                  background:"#13161f", border:"1px solid #1e2130",
                  borderRadius:10, padding:"14px 18px",
                  marginBottom:10,
                  display:"flex", alignItems:"center", gap:14,
                }}
              >
                {/* Doc type badge */}
                <span style={{
                  fontSize:10, padding:"3px 8px", borderRadius:99,
                  background: clr.bg, color: clr.color,
                  fontWeight:500, whiteSpace:"nowrap", flexShrink:0,
                }}>
                  {doc.doc_type.replace("_", " ")}
                </span>

                {/* Info */}
                <div style={{ flex:1, minWidth:0 }}>
                  <div style={{
                    fontSize:13, fontWeight:500, color:"#e2e8f0",
                    whiteSpace:"nowrap", overflow:"hidden", textOverflow:"ellipsis",
                  }}>
                    {doc.filename}
                  </div>
                  <div style={{ fontSize:11, color:"#4b5563", marginTop:2 }}>
                    {doc.transaction_type || "general"} ·{" "}
                    {doc.chunk_count} chunks ·{" "}
                    indexed {formatDate(doc.indexed_at)}
                  </div>
                </div>

                {/* Delete */}
                <button
                  onClick={() => handleDelete(doc)}
                  disabled={deleteMut.isPending}
                  style={{
                    background:"transparent", border:"1px solid #2d3148",
                    borderRadius:6, padding:"5px 10px",
                    color:"#f87171", cursor:"pointer", flexShrink:0,
                    display:"inline-flex", alignItems:"center", gap:4,
                    fontSize:11,
                  }}
                >
                  <Trash2 size={11} /> Remove
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
