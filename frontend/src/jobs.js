import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import { useAuth } from "./auth-context.js";

const PENDING_STATUSES = new Set(["queued", "processing"]);
const MAX_POLL_DELAY_MS = 30000;

export const isPending = (job) => Boolean(job && PENDING_STATUSES.has(job.status));

function storedJobId(key) {
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function storeJobId(key, id) {
  try {
    if (id) window.sessionStorage.setItem(key, id);
    else window.sessionStorage.removeItem(key);
  } catch {
    // Storage can be unavailable (private mode); resuming is only a convenience.
  }
}

export function formatDuration(seconds) {
  const safe = Math.max(0, Math.floor(seconds));
  return `${Math.floor(safe / 60)}:${String(safe % 60).padStart(2, "0")}`;
}

export function jobStatusLabel(job, elapsedSeconds) {
  if (!job) return "";
  if (job.status === "queued") return `Đang xếp hàng · ${formatDuration(elapsedSeconds)}`;
  if (job.status === "processing") return `AI đang tạo · ${formatDuration(elapsedSeconds)}`;
  return "";
}

/**
 * Runs one generation job of the given kind ("image" | "video" | "website").
 * The server does the work in the background; this hook starts it, polls its
 * status, and resumes polling when the user comes back to the page.
 */
export function useGenerationJob(kind, { pollMs = 2000, onFinish, onResume } = {}) {
  const storageKey = `webai:job:${kind}`;
  const { setCredits } = useAuth();
  const [job, setJob] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [requestError, setRequestError] = useState("");
  const [now, setNow] = useState(() => Date.now());
  const callbacks = useRef({ onFinish, onResume, setCredits });
  callbacks.current = { onFinish, onResume, setCredits };

  useEffect(() => {
    const id = storedJobId(storageKey);
    if (!id) return undefined;
    let active = true;
    api(`/api/generations/${id}`)
      .then((generation) => {
        if (!active) return;
        setJob(generation);
        callbacks.current.setCredits(generation.credits_balance);
        callbacks.current.onResume?.(generation);
        if (!isPending(generation)) storeJobId(storageKey, null);
      })
      .catch(() => storeJobId(storageKey, null));
    return () => {
      active = false;
    };
  }, [storageKey]);

  const jobId = job?.id;
  const pending = isPending(job);
  const jobStatus = job?.status;

  useEffect(() => {
    if (!pending) return undefined;
    let active = true;
    let failures = 0;
    let timer;

    const poll = async () => {
      try {
        const generation = await api(`/api/generations/${jobId}`);
        if (!active) return;
        failures = 0;
        callbacks.current.setCredits(generation.credits_balance);
        if (isPending(generation)) {
          timer = window.setTimeout(poll, pollMs);
          setJob(generation);
        } else {
          storeJobId(storageKey, null);
          setJob(generation);
          callbacks.current.onFinish?.(generation);
        }
      } catch (error) {
        if (!active) return;
        if (error.status === 401 || error.status === 404) {
          storeJobId(storageKey, null);
          setJob(null);
          return;
        }
        // Network hiccup: keep the job and retry with backoff.
        failures += 1;
        timer = window.setTimeout(poll, Math.min(MAX_POLL_DELAY_MS, pollMs * 2 ** failures));
      }
    };

    timer = window.setTimeout(poll, pollMs);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [jobId, jobStatus, pending, pollMs, storageKey]);

  useEffect(() => {
    if (!pending) return undefined;
    setNow(Date.now());
    const ticker = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(ticker);
  }, [pending]);

  async function start(path, body) {
    setSubmitting(true);
    setRequestError("");
    try {
      const generation = await api(path, { method: "POST", body: JSON.stringify(body) });
      callbacks.current.setCredits(generation.credits_balance);
      setJob(generation);
      if (isPending(generation)) storeJobId(storageKey, generation.id);
      else callbacks.current.onFinish?.(generation);
      return generation;
    } catch (error) {
      setRequestError(error.message);
      return null;
    } finally {
      setSubmitting(false);
    }
  }

  const startedAt = job?.created_at ? Date.parse(job.created_at) : now;
  const elapsedSeconds = Math.max(0, (now - startedAt) / 1000);
  const failedMessage = job?.status === "failed"
    ? `${job.error_message || "Không thể tạo nội dung."} Credit đã được hoàn lại.`
    : "";

  return {
    job,
    busy: submitting || pending,
    pending,
    error: requestError || failedMessage,
    elapsedSeconds,
    statusLabel: jobStatusLabel(job, elapsedSeconds),
    start,
  };
}
