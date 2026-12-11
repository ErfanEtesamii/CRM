"use client";
import { Suspense } from "react";
import BoardPage from "@/components/pipelines/board-page";

export default function Page() {
  return <Suspense><BoardPage kind="case" /></Suspense>;
}
