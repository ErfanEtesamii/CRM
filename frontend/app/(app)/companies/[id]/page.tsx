"use client";
import { use } from "react";
import Profile from "@/components/people/profile";

export default function CompanyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <Profile entity="company" id={id} />;
}
