"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, Eye, EyeOff, Moon, Sun } from "lucide-react";
import { Button, Input, Label } from "@/components/ui";
import { useTheme } from "@/components/providers";
import { WELCOME_KEY } from "@/components/welcome-screen";
import { ApiError, login } from "@/lib/api";

function ThemeToggleLite() {
  const { mode, setMode } = useTheme();
  const dark = mode === "dark" || (mode === "system" && typeof document !== "undefined" && document.documentElement.dataset.theme === "dark");
  return <button aria-label={dark ? "تم روشن" : "تم تاریک"} onClick={() => setMode(dark ? "light" : "dark")} className="flex h-11 w-11 items-center justify-center rounded-md text-hint hover:bg-ov hover:text-text">{dark ? <Sun size={18} /> : <Moon size={18} />}</button>;
}

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);
  const [show, setShow] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
      try { sessionStorage.removeItem(WELCOME_KEY); } catch { /* ignore */ }
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ارتباط با سرور برقرار نشد");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <section className="relative flex flex-col justify-between overflow-hidden p-8 text-[var(--rail-fg)] max-lg:hidden" style={{ background: "linear-gradient(160deg, var(--panel-a) 0%, var(--panel-b) 100%)" }}>
        <span aria-hidden className="pointer-events-none absolute -right-20 -top-28 h-[28rem] w-[28rem] rounded-full opacity-40 blur-3xl" style={{ background: "radial-gradient(circle, var(--accent), transparent 68%)" }} />
        <span aria-hidden className="pointer-events-none absolute -bottom-36 -left-20 h-[24rem] w-[24rem] rounded-full opacity-30 blur-3xl" style={{ background: "radial-gradient(circle, var(--teal), transparent 68%)" }} />
        <span aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.04]" style={{ backgroundImage: "radial-gradient(var(--rail-fg) 1px, transparent 1px)", backgroundSize: "26px 26px" }} />
        <div className="relative flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent text-xl font-black text-on-accent shadow-lift" style={{ boxShadow: "0 10px 26px -8px var(--accent)" }} aria-hidden>ف</span>
          <span className="text-xl font-extrabold">فرازهنر</span>
        </div>
        <div className="relative max-w-md space-y-6">
          <h2 className="text-3xl font-bold leading-tight">همه‌ی مشتری‌ها، معامله‌ها و پیگیری‌ها در یک جا</h2>
          <ul className="space-y-4 text-[15px] opacity-90">
            <li className="flex items-start gap-3"><span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent/20 text-accent" aria-hidden><span className="h-1.5 w-1.5 rounded-full bg-accent" /></span>هر روز می‌دانید کدام پیگیری عقب افتاده است.</li>
            <li className="flex items-start gap-3"><span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-teal/20 text-teal" aria-hidden><span className="h-1.5 w-1.5 rounded-full bg-teal" /></span>سفارش‌های سایت و بازارها خودکار وارد می‌شوند.</li>
            <li className="flex items-start gap-3"><span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent/20 text-accent" aria-hidden><span className="h-1.5 w-1.5 rounded-full bg-accent" /></span>پیامک، تیکت و باشگاه مشتریان کنار پرونده‌ی هر مشتری است.</li>
          </ul>
        </div>
        <p className="relative text-xs opacity-60">مدیریت ارتباط با مشتری فرازهنر</p>
      </section>
      <section className="relative flex items-center justify-center p-4 sm:p-8">
        <div className="absolute left-4 top-4"><ThemeToggleLite /></div>
        <div className="w-full max-w-sm animate-in fade-in slide-in-from-bottom-2 duration-300">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent text-lg font-black text-on-accent shadow-md" aria-hidden>ف</span>
            <span className="text-lg font-extrabold">فرازهنر</span>
          </div>
          <h1 className="mb-1 text-2xl font-bold">ورود</h1>
          <p className="mb-6 text-sm text-hint">ایمیل و رمز عبور خود را وارد کنید.</p>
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
                <div className="relative">
                  <Input id="password" type={show ? "text" : "password"} dir="ltr" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required className="pl-11" />
                  <button type="button" aria-label={show ? "پنهان کردن رمز" : "نمایش رمز"} onClick={() => setShow(!show)} className="absolute left-1 top-1 flex h-9 w-9 items-center justify-center rounded-md text-hint hover:text-text">{show ? <EyeOff size={16} /> : <Eye size={16} />}</button>
                </div>
              </div>
              {error && <p role="alert" className="flex items-center gap-2 rounded-md bg-danger-soft p-3 text-sm text-danger"><AlertTriangle size={16} aria-hidden />{error}</p>}
              <Button type="submit" size="lg" className="w-full" loading={busy}>{busy ? "در حال ورود…" : "ورود"}</Button>
              <button type="button" className="text-sm text-hint underline-offset-4 hover:text-text hover:underline" onClick={() => setForgot(true)}>رمز عبور را فراموش کرده‌ام</button>
            </form>
          )}
        </div>
      </section>
    </main>
  );
}
