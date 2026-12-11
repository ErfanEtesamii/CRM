"use client";
// Create/edit form for a person or a company, with a live duplicate warning (SPEC 3.3 step 1).
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { faDigits, toAsciiDigits } from "@/lib/fa";
import { jalaliToIso, jDate } from "@/lib/jalali";
import { Button, Input, Label, Modal, Select } from "@/components/ui";

type Entity = "person" | "company";
const KINDS = [["mobile", "موبایل"], ["phone", "تلفن"], ["fax", "فکس"], ["whatsapp", "واتس‌اپ"]];

export default function ContactForm({ entity, open, onClose, initial, onSaved }: {
  entity: Entity; open: boolean; onClose: () => void; initial?: any; onSaved: (id: string) => void;
}) {
  const editing = !!initial?.id;
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users"), enabled: open });
  const groups = useQuery({ queryKey: ["contact-groups", entity], queryFn: () => api(`/contact-groups?entity=${entity}`), enabled: open });
  const blank = { first_name: "", last_name: "", name: "", job_title: "", manual_code: "", owner_id: "", vip: false,
    birthday: "", gender: "", national_id: "", economic_code: "", industry: "", notes_summary: "",
    phones: [{ number: "", kind: "mobile", sms_opt_out: false }], emails: [""],
    addresses: [{ province: "", city: "", address_line: "", postal_code: "" }], group_ids: [] as string[] };
  const [f, setF] = useState<any>(blank);
  const [dups, setDups] = useState<any[]>([]);
  const [blocked, setBlocked] = useState<any>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setErr(""); setBlocked(null); setDups([]);
    if (initial) {
      setF({ ...blank, ...initial,
        birthday: initial.birthday_jalali ? toAsciiDigits(initial.birthday_jalali) : "",
        phones: initial.phones?.length ? initial.phones.map((p: any) => ({ number: p.number, kind: p.kind, sms_opt_out: p.sms_opt_out })) : blank.phones,
        emails: initial.emails?.length ? initial.emails : [""],
        addresses: initial.addresses?.length ? initial.addresses : blank.addresses,
        group_ids: (initial.groups ?? []).map((g: any) => g.id), owner_id: initial.owner_id ?? "" });
    } else setF(blank);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initial?.id]);

  // live duplicate check while typing (debounced)
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(async () => {
      const phones = f.phones.map((p: any) => p.number).filter((n: string) => n.replace(/\D/g, "").length >= 7);
      const emails = f.emails.filter((e: string) => e.includes("@"));
      const name = entity === "person" ? `${f.first_name} ${f.last_name}`.trim() : f.name;
      if (!phones.length && !emails.length && name.length < 3) return setDups([]);
      try {
        const r = await api("/people/check-duplicates", { method: "POST", json: {
          entity, phones, emails, name, city: f.addresses[0]?.city || null, national_id: f.national_id || null,
          exclude_id: initial?.id ?? null } });
        setDups(r);
      } catch {}
    }, 500);
    return () => clearTimeout(t);
  }, [f.phones, f.emails, f.first_name, f.last_name, f.name, f.national_id, f.addresses, open, entity, initial?.id]);

  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v }));
  const setItem = (k: string, i: number, v: any) => setF((o: any) => ({ ...o, [k]: o[k].map((x: any, j: number) => (j === i ? v : x)) }));

  async function save(force = false) {
    setBusy(true); setErr("");
    const body: any = {
      phones: f.phones.filter((p: any) => p.number.trim()).map((p: any, i: number) => ({ ...p, number: toAsciiDigits(p.number), is_primary: i === 0 })),
      emails: f.emails.filter((e: string) => e.trim()),
      addresses: f.addresses.filter((a: any) => a.city || a.address_line || a.province),
      group_ids: f.group_ids, owner_id: f.owner_id || null, vip: f.vip, manual_code: f.manual_code || null,
      notes_summary: f.notes_summary || null,
    };
    if (entity === "person") {
      Object.assign(body, { first_name: f.first_name || null, last_name: f.last_name || null, job_title: f.job_title || null,
        gender: f.gender || null, birthday: f.birthday ? jalaliToIso(toAsciiDigits(f.birthday)) : null });
      if (editing && f.display_name && f.display_name !== initial.display_name) body.display_name = f.display_name;
    } else {
      Object.assign(body, { name: f.name, national_id: f.national_id || null, economic_code: f.economic_code || null, industry: f.industry || null });
    }
    const base = entity === "person" ? "/people" : "/companies";
    try {
      if (editing) {
        await api(`${base}/${initial.id}`, { method: "PATCH", json: body });
        onSaved(initial.id);
      } else {
        const r = await api(base, { method: "POST", json: { ...body, force } });
        onSaved(r.id);
      }
      onClose();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.detail?.code === "duplicate") setBlocked(e.detail);
      else if (e instanceof ApiError && e.detail?.errors) setErr(Object.entries(e.detail.errors).map(([k, v]) => `${k}: ${v}`).join("، "));
      else setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const title = editing ? "ویرایش" : entity === "person" ? "شخص جدید" : "شرکت جدید";
  const link = (d: any) => (entity === "person" ? `/people/${d.id}` : `/companies/${d.id}`);
  return (
    <Modal open={open} onClose={onClose} title={title}>
      <div className="max-h-[70vh] space-y-3 overflow-y-auto p-1">
        {entity === "person" ? (
          <div className="grid grid-cols-2 gap-2">
            <div><Label htmlFor="cf-first">نام</Label><Input id="cf-first" value={f.first_name ?? ""} onChange={(e) => set("first_name", e.target.value)} /></div>
            <div><Label htmlFor="cf-last">نام خانوادگی</Label><Input id="cf-last" value={f.last_name ?? ""} onChange={(e) => set("last_name", e.target.value)} /></div>
            {editing && <div className="col-span-2"><Label htmlFor="cf-dn">نام نمایشی (در پیامک‌ها استفاده می‌شود)</Label>
              <Input id="cf-dn" value={f.display_name ?? ""} onChange={(e) => set("display_name", e.target.value)} />
              {initial?.name_raw && <p className="mt-1 text-xs text-stone-500">نام اصلی از فروشگاه: <span dir="ltr">{initial.name_raw}</span></p>}</div>}
          </div>
        ) : (
          <div><Label htmlFor="cf-name">نام شرکت</Label><Input id="cf-name" value={f.name ?? ""} onChange={(e) => set("name", e.target.value)} /></div>
        )}
        <div>
          <Label>شماره‌ها</Label>
          {f.phones.map((p: any, i: number) => (
            <div key={i} className="mb-1 flex gap-1">
              <Select value={p.kind} onChange={(e) => setItem("phones", i, { ...p, kind: e.target.value })} aria-label="نوع شماره" className="w-28">
                {KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </Select>
              <Input dir="ltr" value={p.number} placeholder="09121234567" aria-label="شماره"
                onChange={(e) => setItem("phones", i, { ...p, number: e.target.value })} />
              <label className="flex items-center gap-1 whitespace-nowrap text-xs" title="پیامک تبلیغاتی ارسال نشود">
                <input type="checkbox" checked={!!p.sms_opt_out} onChange={(e) => setItem("phones", i, { ...p, sms_opt_out: e.target.checked })} /> لغو پیامک
              </label>
              {f.phones.length > 1 && <button aria-label="حذف شماره" onClick={() => set("phones", f.phones.filter((_: any, j: number) => j !== i))}><X size={16} /></button>}
            </div>
          ))}
          <Button variant="ghost" onClick={() => set("phones", [...f.phones, { number: "", kind: "mobile" }])}><Plus size={14} /> شماره دیگر</Button>
        </div>
        <div>
          <Label>ایمیل</Label>
          {f.emails.map((e: string, i: number) => (
            <Input key={i} dir="ltr" className="mb-1" value={e} aria-label="ایمیل" onChange={(ev) => setItem("emails", i, ev.target.value)} />
          ))}
        </div>
        {dups.length > 0 && (
          <div role="status" className="rounded-lg border border-amber-300 bg-amber-50 p-2 text-sm">
            <p className="font-medium">ممکن است تکراری باشد:</p>
            {dups.map((d) => (
              <p key={d.id}>{d.visible ? <Link className="text-brand underline" href={link(d)} target="_blank">{d.title}</Link> : <span>{d.title}</span>}
                {" "}— {d.reasons.join("، ")} <span className="text-stone-500">(امتیاز {faDigits(d.score)})</span></p>
            ))}
          </div>
        )}
        <div className="grid grid-cols-2 gap-2">
          {entity === "person" ? (<>
            <div><Label htmlFor="cf-job">سمت</Label><Input id="cf-job" value={f.job_title ?? ""} onChange={(e) => set("job_title", e.target.value)} /></div>
            <div><Label htmlFor="cf-bd">تاریخ تولد (۱۳۷۰/۰۵/۱۲)</Label><Input id="cf-bd" dir="ltr" value={f.birthday} onChange={(e) => set("birthday", e.target.value)} /></div>
            <div><Label htmlFor="cf-g">جنسیت</Label><Select id="cf-g" value={f.gender ?? ""} onChange={(e) => set("gender", e.target.value)}>
              <option value="">—</option><option value="male">آقا</option><option value="female">خانم</option></Select></div>
          </>) : (<>
            <div><Label htmlFor="cf-nid">شناسه ملی</Label><Input id="cf-nid" dir="ltr" value={f.national_id ?? ""} onChange={(e) => set("national_id", e.target.value)} /></div>
            <div><Label htmlFor="cf-eco">کد اقتصادی</Label><Input id="cf-eco" dir="ltr" value={f.economic_code ?? ""} onChange={(e) => set("economic_code", e.target.value)} /></div>
            <div><Label htmlFor="cf-ind">صنعت</Label><Input id="cf-ind" value={f.industry ?? ""} onChange={(e) => set("industry", e.target.value)} /></div>
          </>)}
          <div><Label htmlFor="cf-code">کد دستی</Label><Input id="cf-code" value={f.manual_code ?? ""} onChange={(e) => set("manual_code", e.target.value)} /></div>
          <div><Label htmlFor="cf-owner">مسئول</Label><Select id="cf-owner" value={f.owner_id} onChange={(e) => set("owner_id", e.target.value)}>
            <option value="">خودم</option>{(users.data ?? []).filter((u: any) => u.is_active).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select></div>
          <label className="flex items-center gap-2 pt-6 text-sm"><input type="checkbox" checked={!!f.vip} onChange={(e) => set("vip", e.target.checked)} /> VIP</label>
        </div>
        <div>
          <Label>آدرس</Label>
          {f.addresses.map((a: any, i: number) => (
            <div key={i} className="mb-1 grid grid-cols-4 gap-1">
              <Input placeholder="استان" aria-label="استان" value={a.province ?? ""} onChange={(e) => setItem("addresses", i, { ...a, province: e.target.value })} />
              <Input placeholder="شهر" aria-label="شهر" value={a.city ?? ""} onChange={(e) => setItem("addresses", i, { ...a, city: e.target.value })} />
              <Input placeholder="نشانی" aria-label="نشانی" value={a.address_line ?? ""} onChange={(e) => setItem("addresses", i, { ...a, address_line: e.target.value })} />
              <Input placeholder="کد پستی" aria-label="کد پستی" dir="ltr" value={a.postal_code ?? ""} onChange={(e) => setItem("addresses", i, { ...a, postal_code: e.target.value })} />
            </div>
          ))}
          <Button variant="ghost" onClick={() => set("addresses", [...f.addresses, { city: "" }])}><Plus size={14} /> آدرس دیگر</Button>
        </div>
        <div>
          <Label>گروه‌ها</Label>
          <div className="flex flex-wrap gap-2">
            {(groups.data ?? []).map((g: any) => (
              <label key={g.id} className="flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs">
                <input type="checkbox" checked={f.group_ids.includes(g.id)}
                  onChange={(e) => set("group_ids", e.target.checked ? [...f.group_ids, g.id] : f.group_ids.filter((x: string) => x !== g.id))} />
                {g.name}
              </label>
            ))}
          </div>
        </div>
        <div><Label htmlFor="cf-notes">توضیحات</Label><Input id="cf-notes" value={f.notes_summary ?? ""} onChange={(e) => set("notes_summary", e.target.value)} /></div>
        {blocked && (
          <div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-2 text-sm">
            <p className="font-medium">{blocked.message}</p>
            {blocked.duplicates.map((d: any) => <p key={d.id}><Link className="text-brand underline" href={link(d)}>باز کردن «{d.title}»</Link> — {d.reasons.join("، ")}</p>)}
            {blocked.can_force
              ? <Button variant="outline" className="mt-2" onClick={() => save(true)}>با این حال جدید ثبت کن (شماره مشترک)</Button>
              : <p className="mt-1 text-xs text-stone-600">برای ثبت با شماره تکراری، دسترسی «ثبت شخص تکراری» لازم است.</p>}
          </div>
        )}
        {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      </div>
      <div className="mt-3 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>انصراف</Button>
        <Button disabled={busy} onClick={() => save(false)}>ذخیره</Button>
      </div>
    </Modal>
  );
}
