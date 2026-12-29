"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

// The settings list sits beside every settings page, so there is no empty hub: open the first section.
export default function SettingsHome() {
  const router = useRouter();
  useEffect(() => { router.replace("/settings/users"); }, [router]);
  return null;
}
