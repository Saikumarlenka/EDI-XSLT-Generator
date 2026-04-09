import { create } from "zustand";

export const useJobStore = create((set) => ({
  activeJobId: null,
  activeJob: null,
  isPolling: false,

  setActiveJobId: (id) => set({ activeJobId: id, activeJob: null, isPolling: true }),
  setActiveJob:   (job) => set({ activeJob: job }),
  setPolling:     (v) =>   set({ isPolling: v }),
  clearActiveJob: () =>    set({ activeJobId: null, activeJob: null, isPolling: false }),
}));
