"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, Eye, EyeOff } from "lucide-react";
import { Button, Input, Label } from "@/components/ui";
import WelcomeShell, { lalezar } from "@/components/welcome-shell";
import { WELCOME_KEY } from "@/components/welcome-screen";
import { ApiError, login } from "@/lib/api";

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
      // the login page already is the welcome screen, so it is not shown a second time
      try { sessionStorage.setItem(WELCOME_KEY, "1"); } catch { /* ignore */ }
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ارتباط با سرور برقرار نشد");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="welcome-form h-dvh">
      <WelcomeShell>
        <h1 className="sr-only">ورود</h1>
        <div className="text-start">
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
                  <button type="button" aria-label={show ? "پنهان کردن رمز" : "نمایش رمز"} onClick={() => setShow(!show)} className="absolute left-1 top-0 flex h-9 w-9 items-center justify-center rounded-md text-hint hover:text-text">{show ? <EyeOff size={16} /> : <Eye size={16} />}</button>
                </div>
              </div>
              {error && <p role="alert" className="flex items-center gap-2 rounded-md bg-danger-soft p-3 text-sm text-danger"><AlertTriangle size={16} aria-hidden />{error}</p>}
              <Button type="submit" size="lg" className={`${lalezar.className} w-full !rounded-full !bg-[#08463f] !text-xl !text-[#fbf7ef] hover:!bg-[#0b5a51]`} loading={busy}>{busy ? "در حال ورود…" : "ورود به سامانه"}</Button>
              <button type="button" className="text-sm text-hint underline-offset-4 hover:text-text hover:underline" onClick={() => setForgot(true)}>رمز عبور را فراموش کرده‌ام</button>
            </form>
          )}
        </div>
      </WelcomeShell>
    </main>
  );
}
