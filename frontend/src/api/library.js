import apiClient from "./client";

export const listLibrary = () =>
  apiClient.get("/library").then((r) => r.data);

export const getLibraryStats = () =>
  apiClient.get("/library/stats").then((r) => r.data);

export const uploadDocument = (file, doc_type, transaction_type) => {
  const form = new FormData();
  form.append("file", file);
  form.append("doc_type", doc_type);
  if (transaction_type) form.append("transaction_type", transaction_type);
  return apiClient
    .post("/library/upload", form, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 60_000,
    })
    .then((r) => r.data);
};

export const deleteDocument = (docId) =>
  apiClient.delete(`/library/${docId}`).then((r) => r.data);
