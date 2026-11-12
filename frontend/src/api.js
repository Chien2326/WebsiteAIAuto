export const SESSION_EXPIRED_EVENT = "webai:session-expired";

export async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });

  if (response.status === 204) {
    return null;
  }

  const result = await response.json().catch(() => null);
  if (!response.ok) {
    // A 401 outside the auth endpoints means the session expired; the
    // AuthProvider clears the user and protected routes send them to /login.
    if (response.status === 401 && !path.startsWith("/api/auth/")) {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    }
    const message = result?.detail || "Không thể hoàn tất yêu cầu. Vui lòng thử lại.";
    const error = new Error(typeof message === "string" ? message : "Dữ liệu gửi lên không hợp lệ.");
    error.status = response.status;
    throw error;
  }
  if (result === null) {
    throw new Error("Máy chủ trả về dữ liệu không hợp lệ. Vui lòng thử lại.");
  }
  return result;
}

// Fetches a file (GET, or POST when a body is given) and saves it as `filename`.
export async function downloadFile(path, filename, body) {
  const response = await fetch(path, {
    credentials: "same-origin",
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    const result = await response.json().catch(() => null);
    const message = typeof result?.detail === "string" ? result.detail : "Không thể tải tệp. Vui lòng thử lại.";
    throw new Error(message);
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
