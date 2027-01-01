import "@fontsource-variable/vazirmatn";
import "./tokens.css";
import "./globals.css";
import "./club.css";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import Providers from "@/components/providers";
import Pwa from "@/components/pwa";

export const metadata: Metadata = {
  title: "فرازهنر | مدیریت ارتباط با مشتری", description: "Faraz CRM", manifest: "/manifest.webmanifest",
  icons: { apple: "/apple-touch-icon.png" }, appleWebApp: { capable: true, title: "فراز CRM", statusBarStyle: "default" },
};
export const viewport = { themeColor: [{ media: "(prefers-color-scheme: dark)", color: "#17143a" }, { media: "(prefers-color-scheme: light)", color: "#f4f3fb" }], width: "device-width", initialScale: 1 };

// sets the theme before first paint (no flash); the choice is light | dark | system
const THEME_INIT = `try{var m=localStorage.getItem("faraz-theme")||"system";var t=m==="system"?(matchMedia("(prefers-color-scheme: light)").matches?"light":"dark"):m;document.documentElement.dataset.theme=t;document.documentElement.classList.toggle("dark",t==="dark");}catch(e){document.documentElement.dataset.theme="dark";document.documentElement.classList.add("dark")}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="fa" dir="rtl" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: THEME_INIT }} /></head>
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:right-3 focus:top-3 focus:z-[100] focus:rounded-md focus:bg-accent focus:px-3 focus:py-2 focus:text-on-accent">پرش به محتوا</a>
        <Providers>{children}</Providers>
        <Pwa />
      </body>
    </html>
  );
}
