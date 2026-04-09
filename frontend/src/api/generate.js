import apiClient from "./client";

// Submit plain text requirement → returns { job_id, status, message }
export const generateFromText = ({ requirement_text, transaction_type }) =>
  apiClient.post("/generate", { requirement_text, transaction_type }).then((r) => r.data);

// Upload a .docx/.pdf/.txt file → returns { job_id, status, message }
export const generateFromFile = (file, transaction_type) => {
  const form = new FormData();
  form.append("file", file);
  form.append("transaction_type", transaction_type);
  return apiClient
    .post("/generate/upload", form, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 60_000,
    })
    .then((r) => r.data);
};

// Poll one job by ID → returns full JobStatusResponse
export const getJob = (jobId) =>
  apiClient.get(`/jobs/${jobId}`).then((r) => r.data);

// List all jobs → returns JobListItem[]
export const listJobs = ({ limit = 50, offset = 0 } = {}) =>
  apiClient.get("/jobs", { params: { limit, offset } }).then((r) => r.data);

// Health check → returns HealthResponse
export const getHealth = () =>
  apiClient.get("/health").then((r) => r.data);
