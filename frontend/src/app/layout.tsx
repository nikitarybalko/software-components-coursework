import type { Metadata, Viewport } from "next";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "Дашборд Командира · Wargame Broker",
  description: "Обстановка на полі бою, зони огляду та керування життєвим циклом симуляції",
};

export const viewport: Viewport = {
  themeColor: "#e9e3cf",
  colorScheme: "light",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="uk">
      <body>{children}</body>
    </html>
  );
}
