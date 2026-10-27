import type { Metadata } from "next";
import type { Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "OptiFactory",
  description: "Optimización y simulación de una fábrica académica de cables",
  manifest: "/manifest.webmanifest",
};

export const viewport: Viewport = {
  themeColor: "#101b2b",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es">
      <body>{children}</body>
    </html>
  );
}
