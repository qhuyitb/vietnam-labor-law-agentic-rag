"use client";

import { ArrowLeftIcon, ScaleIcon } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { safeAdminNext } from "@/lib/adminQuery.ts";
import { errorMessage, login } from "@/lib/api.ts";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { useAuth } from "../AuthProvider";

// Form đăng nhập của khu quản trị. Đăng nhập xong: quản trị viên sang `?next=` (chỉ đường trong
// /admin, xem safeAdminNext), tài khoản thường thì báo không có quyền và ở lại trang.
export function AdminLogin() {
  const { user, loading, setUser } = useAuth();
  const router = useRouter();
  const next = safeAdminNext(useSearchParams().get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Đã đăng nhập bằng tài khoản quản trị (mở lại trang này) thì vào thẳng khu quản trị
  const isAdmin = user?.role === "admin";
  useEffect(() => {
    if (isAdmin) router.replace(next);
  }, [isAdmin, next, router]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const signedIn = await login(email, password);
      setUser(signedIn);
      if (signedIn.role !== "admin") {
        setError(`Tài khoản ${signedIn.email} không có quyền quản trị.`);
        setBusy(false);
      }
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  const blocked = user && !isAdmin;

  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-6 bg-background p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-3">
          <span
            className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground"
            aria-hidden="true"
          >
            <ScaleIcon className="size-5" />
          </span>
          <span className="grid leading-tight">
            <span className="font-semibold">Quản trị</span>
            <span className="text-sm text-muted-foreground">Hỏi đáp pháp luật lao động</span>
          </span>
        </div>

        <form onSubmit={onSubmit} className="rounded-xl border bg-card p-6 shadow-sm" noValidate>
          <h1 className="text-xl font-semibold tracking-tight">Đăng nhập quản trị</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Dùng tài khoản quản trị viên được cấp bằng lệnh <code className="text-xs">make create-admin</code>.
          </p>

          <div className="mt-5 flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="admin-email">Email</Label>
              <Input
                id="admin-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                required
                className="h-10"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="admin-password">Mật khẩu</Label>
              <Input
                id="admin-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
                className="h-10"
              />
            </div>
            {(error || blocked) && (
              <p role="alert" className="rounded-md bg-bad-soft px-3 py-2 text-sm text-bad">
                {error ?? `Tài khoản ${user?.email} không có quyền quản trị.`}
              </p>
            )}
            <Button
              type="submit"
              size="lg"
              className="h-10"
              disabled={busy || loading || isAdmin || !email || !password}
            >
              {busy || isAdmin ? "Đang đăng nhập…" : "Đăng nhập"}
            </Button>
          </div>
        </form>

        <Link
          href="/"
          className="mt-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
        >
          <ArrowLeftIcon className="size-4" aria-hidden="true" />
          Về trang chủ
        </Link>
      </div>
    </div>
  );
}
