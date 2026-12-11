"use client";
import { use } from "react";
import ItemDetail from "@/components/pipelines/item-detail";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <ItemDetail id={id} />;
}
