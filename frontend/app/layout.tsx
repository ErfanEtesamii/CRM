import "@fontsource-variable/vazirmatn";
import "./globals.css";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import Providers from "@/components/providers";
import Pwa from "@/components/pwa";

export const metadata: Metadata = {
  title: "فرازهنر | مدیریت ارتباط با مشتری", description: "Faraz CRM", manifest: "/manifest.webmanifest",
  icons: { apple: "/apple-touch-icon.png" }, appleWebApp: { capable: true, title: "فراز CRM", statusBarStyle: "default" },
};
export const viewport = { themeColor: "#9a3412", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="fa" dir="rtl" suppressHydrationWarning>
      <body>
        <Providers>{children}</Providers>
        <Pwa />
      </body>
    </html>
  );
}
