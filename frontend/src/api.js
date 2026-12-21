export const SESSION_EXPIRED_EVENT = "webai:session-expired";

export const ERROR_MESSAGES = {
  INSUFFICIENT_CREDITS: "Bạn đã hết credit, vui lòng nạp thêm.",
  RATE_LIMITED: "Bạn thao tác quá nhanh, vui lòng thử lại sau ít phút.",
  INVALID_INPUT: "Nội dung yêu cầu không hợp lệ.",
  UNAUTHORIZED: "Vui lòng đăng nhập để tiếp tục.",
  FORBIDDEN: "Bạn không có quyền thực hiện thao tác này.",
  NOT_FOUND: "Không tìm thấy nội dung yêu cầu.",
  PROVIDER_ERROR: "Dịch vụ AI đang gặp sự cố, vui lòng thử lại sau.",
  PROVIDER_UNAVAILABLE: "Dịch vụ AI tạm thời không khả dụng, vui lòng thử lại sau.",
  DATABASE_UNAVAILABLE: "Hệ thống đang bận, vui lòng thử lại sau.",
  GENERATION_INTERRUPTED: "Yêu cầu bị gián đoạn. Credit đã được hoàn lại.",
  SYSTEM_ERROR: "Hệ thống đang gặp sự cố.",
};

export function friendlyErrorMessage(code) {
  return ERROR_MESSAGES[code] || ERROR_MESSAGES.SYSTEM_ERROR;
}

function codeForStatus(status) {
  if (status === 402) return "INSUFFICIENT_CREDITS";
  if (status === 429) return "RATE_LIMITED";
  if ([400, 415, 422].includes(status)) return "INVALID_INPUT";
  if (status === 401) return "UNAUTHORIZED";
  if (status === 403) return "FORBIDDEN";
  if (status === 404) return "NOT_FOUND";
  return "SYSTEM_ERROR";
}

function apiError(code, status) {
  const normalizedCode = ERROR_MESSAGES[code] ? code : codeForStatus(status);
  const error = new Error(friendlyErrorMessage(normalizedCode));
  error.code = normalizedCode;
  error.status = status;
  return error;
}

export async function api(path, options = {}) {
  const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
  let response;
  try {
    response = await fetch(path, {
      credentials: "same-origin",
      // Generation/payment status is live state; browsers or forwarding proxies
      // must not reuse an earlier response while a background job is running.
      cache: "no-store",
      ...options,
      headers: {
        ...(options.body && !isFormData ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw apiError("SYSTEM_ERROR", 0);
  }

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
    throw apiError(result?.error?.code, response.status);
  }
  if (result === null) {
    throw apiError("SYSTEM_ERROR", response.status || 500);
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
    throw apiError(result?.error?.code, response.status);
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
