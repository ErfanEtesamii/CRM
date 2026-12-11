"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Button, Card, Input, Label } from "@/components/ui";
import { ApiError, login } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ارتباط با سرور برقرار نشد");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm p-6">
        <h1 className="mb-1 text-xl font-bold text-brand">فرازهنر</h1>
        <p className="mb-6 text-sm text-stone-500">برای ورود به سامانه مدیریت مشتریان، ایمیل و رمز عبور خود را وارد کنید.</p>
        {forgot ? (
          <div className="space-y-3 text-sm">
            <p>برای بازیابی رمز عبور با مدیر سیستم تماس بگیرید تا رمز تازه برایتان تعیین کند.</p>
            <Button variant="outline" onClick={() => setForgot(false)}>بازگشت به ورود</Button>
          </div>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            <div>
              <Label htmlFor="email">ایمیل</Label>
              <Input id="email" type="email" dir="ltr" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </div>
            <div>
              <Label htmlFor="password">رمز عبور</Label>
              <Input id="password" type="password" dir="ltr" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
            {error && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-red-700">{error}</p>}
            <Button type="submit" className="w-full" disabled={busy}>{busy ? "در حال ورود…" : "ورود"}</Button>
            <button type="button" className="text-sm text-stone-500 underline" onClick={() => setForgot(true)}>رمز عبور را فراموش کرده‌ام</button>
          </form>
        )}
      </Card>
    </main>
  );
}
