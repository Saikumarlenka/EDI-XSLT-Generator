import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { getJob } from "@/api/generate";
import { useJobStore } from "@/store/jobStore";

const TERMINAL = ["completed", "failed"];

export function useJobPoller(jobId) {
  const { setActiveJob, setPolling } = useJobStore();

  const query = useQuery({
    queryKey: ["job", jobId],
    queryFn:  () => getJob(jobId),
    enabled:  !!jobId,
    // Keep refetching every 3s until status is terminal
    refetchInterval: (data) =>
      data && TERMINAL.includes(data.status) ? false : 3000,
  });

  useEffect(() => {
    if (!query.data) return;
    setActiveJob(query.data);
    setPolling(!TERMINAL.includes(query.data.status));
  }, [query.data]);

  return query;
}
