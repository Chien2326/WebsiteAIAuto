import { useEffect, useRef, useState } from "react";
import { api, friendlyErrorMessage } from "./api.js";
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

export function jobStatusLabel(job, elapsedSeconds, kind) {
  if (!job) return "";
  if (job.status === "queued") return `Đang xếp hàng · ${formatDuration(elapsedSeconds)}`;
  if (job.status === "processing") {
    const process = kind === "video"
      ? "AI đang tạo video"
      : "AI đang tạo";
    return `${process} · ${formatDuration(elapsedSeconds)}`;
  }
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
  const [cancelling, setCancelling] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const lastRequest = useRef(null);
  const startLock = useRef(false);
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
    const refreshWhenVisible = () => {
      if (document.visibilityState !== "visible" || !active) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(poll, 0);
    };
    document.addEventListener("visibilitychange", refreshWhenVisible);
    window.addEventListener("focus", refreshWhenVisible);
    return () => {
      active = false;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
      window.removeEventListener("focus", refreshWhenVisible);
    };
  }, [jobId, jobStatus, pending, pollMs, storageKey]);

  useEffect(() => {
    if (!pending) return undefined;
    setNow(Date.now());
    const ticker = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(ticker);
  }, [pending]);

  async function start(path, body) {
    if (startLock.current) return null;
    startLock.current = true;
    setSubmitting(true);
    setRequestError("");
    try {
      const requestBody = typeof FormData !== "undefined" && body instanceof FormData
        ? body
        : JSON.stringify(body);
      const generation = await api(path, { method: "POST", body: requestBody });
      lastRequest.current = { path, body };
      callbacks.current.setCredits(generation.credits_balance);
      setJob(generation);
      if (isPending(generation)) storeJobId(storageKey, generation.id);
      else callbacks.current.onFinish?.(generation);
      return generation;
    } catch (error) {
      setRequestError(error.message);
      return null;
    } finally {
      startLock.current = false;
      setSubmitting(false);
    }
  }

  async function retry() {
    if (!lastRequest.current) return null;
    return start(lastRequest.current.path, lastRequest.current.body);
  }

  async function cancel() {
    if (!job?.id || cancelling) return false;
    setCancelling(true);
    setRequestError("");
    try {
      await api(`/api/generations/${job.id}/cancel`, { method: "POST" });
      storeJobId(storageKey, null);
      setJob(null);
      const me = await api("/api/auth/me");
      callbacks.current.setCredits(me.credits_balance);
      return true;
    } catch (error) {
      setRequestError(error.message);
      return false;
    } finally {
      setCancelling(false);
    }
  }

  const startedAt = job?.created_at ? Date.parse(job.created_at) : now;
  const elapsedSeconds = Math.max(0, (now - startedAt) / 1000);
  const failedMessage = job?.status === "failed"
    ? friendlyErrorMessage(job.error_code)
    : "";

  return {
    job,
    busy: submitting || pending,
    pending,
    error: requestError || failedMessage,
    elapsedSeconds,
    statusLabel: jobStatusLabel(job, elapsedSeconds, kind),
    start,
    retry,
    cancel,
    cancelling,
  };
}
