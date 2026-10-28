"use client";

/** Adjunta el token vigente de la sesión a cada petición de los módulos. */
export async function authenticatedFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  try {
    const stored = localStorage.getItem("auth_tokens");
    const tokens = stored ? JSON.parse(stored) as { access_token?: string } : null;
    if (tokens?.access_token) headers.set("Authorization", `Bearer ${tokens.access_token}`);
  } catch {
    // La API rechazará la petición si no hay una sesión válida.
  }
  return fetch(input, { ...init, headers });
}
