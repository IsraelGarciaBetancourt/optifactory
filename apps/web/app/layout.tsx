import type { Metadata } from "next";
import type { Viewport } from "next";
import type { ReactNode } from "react";
import { PwaRegistrar } from "./components/PwaRegistrar";
import { AuthProvider } from "./lib/auth-context";
import "./globals.css";

export const metadata: Metadata = {
  title: "OptiFactory",
  description: "Optimización y simulación de una fábrica académica de cables",
  applicationName: "OptiFactory",
  manifest: "/manifest.webmanifest",
  appleWebApp: {
    capable: true,
    title: "OptiFactory",
    statusBarStyle: "black-translucent",
  },
  formatDetection: {
    telephone: false,
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#101b2b",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es">
      <body>
        <AuthProvider>
          {children}
        </AuthProvider>
        <PwaRegistrar />
      </body>
    </html>
  );
}
