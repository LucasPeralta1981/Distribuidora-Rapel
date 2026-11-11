export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function getCurrentUser() {
  if (typeof window === "undefined") {
    return null;
  }

  const token = window.localStorage.getItem("token");
  const email = window.localStorage.getItem("userEmail");

  if (!token || !email) {
    return null;
  }

  return {
    token,
    email,
    name: window.localStorage.getItem("userName") || "",
    role:
      window.localStorage.getItem("userRole") ||
      window.localStorage.getItem("userTipo") ||
      "",
    type: window.localStorage.getItem("userCustomerType") || "B2C",
  };
}

export async function authFetch(url, options = {}) {
  const user = getCurrentUser();

  if (!user) {
    throw new Error("Tu sesión no está activa. Iniciá sesión para continuar.");
  }

  const headers = new Headers(options.headers || {});
  headers.set("Authorization", "Bearer " + user.token);

  return fetch(url, { ...options, headers });
}
