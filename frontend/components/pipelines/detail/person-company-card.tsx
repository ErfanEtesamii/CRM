"use client";
import CallButton from "@/components/acquisition/call-button";
import Link from "next/link";
import { Copy, Phone } from "lucide-react";
import { faDigits } from "@/lib/fa";
import { Card as Box } from "@/components/ui";
import { PersonPicker, CompanyPicker } from "./pickers";

export default function PersonCompanyCard({ it, patch }: { it: any; patch: (data: any) => void }) {
  return (
    <Box className="space-y-2 text-sm">
      <p className="font-medium">شخص مرتبط</p>
      {it.person ? (
        <div>
          <Link href={`/people/${it.person.id}`} className="text-brand hover:underline">{it.person.name}</Link>
          {it.person.phones.map((p: any) => (
            <div key={p.number} className="flex items-center gap-2 text-xs" dir="ltr">
              <span>{faDigits(p.number)}</span>
              <CallButton number={p.norm} size={12} className="" />
              <button aria-label="کپی" onClick={() => navigator.clipboard?.writeText(p.norm)}><Copy size={12} /></button>
            </div>
          ))}
        </div>
      ) : <PersonPicker onPick={(pid) => patch({ person_id: pid })} />}
      <p className="font-medium">شرکت مرتبط</p>
      {it.company ? <Link href={`/companies/${it.company.id}`} className="text-brand hover:underline">{it.company.name}</Link>
        : <CompanyPicker onPick={(cid) => patch({ company_id: cid })} />}
    </Box>
  );
}
