"use client";

import { useEffect, useState } from "react";
import { authenticatedFetch } from "./api";
import type { ProductionResourcesOverview } from "./production-resources-types";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export function useActiveProductionResources() {
  const [source, setSource] = useState<ProductionResourcesOverview | null>(null);
  const [sourceError, setSourceError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    async function loadResources() {
      try {
        const response = await authenticatedFetch(`${api}/production-resources/overview`, {
          signal: controller.signal,
          cache: "no-store",
        });
        if (response.status === 404) throw new Error("Activa un archivo en Carga y revisión de datos.");
        if (!response.ok) throw new Error("No se pudo consultar el archivo activo.");
        const data: ProductionResourcesOverview = await response.json();
        if (!controller.signal.aborted) setSource(data);
      } catch (error) {
        if (!controller.signal.aborted) setSourceError(error instanceof Error ? error.message : "No se pudo consultar el archivo activo.");
      }
    }
    void loadResources();
    return () => controller.abort();
  }, []);
  return { source, sourceError };
}
