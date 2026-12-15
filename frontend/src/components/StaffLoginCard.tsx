"use client";

import React, { useState } from "react";
import { KeyRound, Lock, ShieldCheck, Stethoscope, UserCog } from "lucide-react";
import { loginStaff, StaffProfile } from "@/lib/api";

interface StaffLoginCardProps {
  clinicSlug?: string;
  clinicName?: string;
  onLoggedIn: (staff: StaffProfile) => void;
}

const QUICK_ACCOUNTS = [
  {
    label: "TPA Coordinator",
    sub: "Ananya Gupta • Claims & Autofill",
    email: "tpa@eye7.in",
    icon: ShieldCheck,
  },
  {
    label: "On-Call MD",
    sub: "Dr. Rahil Chaudhary • Escalations",
    email: "doctor@eye7.in",
    icon: Stethoscope,
  },
  {
    label: "Centre Admin",
    sub: "Vikram Malhotra • All 6 Centres",
    email: "admin@eye7.in",
    icon: UserCog,
  },
];

export default function StaffLoginCard({
  clinicSlug = "eye7",
  clinicName = "Eye7 Hospital",
  onLoggedIn,
}: StaffLoginCardProps) {
  const defaultEmail =
    clinicSlug === "vision-plus-noida"
      ? "tpa@visionplus.in"
      : clinicSlug === "eye7"
      ? "tpa@eye7.in"
      : `tpa@${clinicSlug}.in`;
  const [email, setEmail] = useState(defaultEmail);
  const [password, setPassword] = useState("Eye7@2026");

  React.useEffect(() => {
    setEmail(defaultEmail);
  }, [defaultEmail]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const performLogin = async (loginEmail: string, loginPassword: string) => {
    setError(null);
    setLoading(true);
    try {
      const res = await loginStaff(loginEmail, loginPassword);
      onLoggedIn(res.staff);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    performLogin(email, password);
  };

  return (
    <section className="flex-1 bg-white rounded-2xl border border-slate-200 shadow-sm flex items-center justify-center p-6 h-[640px] lg:h-full">
      <div className="max-w-md w-full space-y-5">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-[#0F4C5C] text-white flex items-center justify-center mx-auto shadow-sm">
            <Lock className="w-6 h-6" />
          </div>
          <h2 className="text-lg font-bold text-slate-900">
            {clinicName} — Staff &amp; TPA Login Required
          </h2>
          <p className="text-xs text-slate-600 leading-relaxed">
            Patient clinical records, IRDAI claim dossiers, insurer portal autofill, and red-flag
            escalations are protected. Please sign in to view or process details.
          </p>
        </div>

        {/* Manual Sign-In Form */}
        <form onSubmit={handleSubmit} className="space-y-3 bg-slate-50 p-4 rounded-xl border border-slate-200">
          <div>
            <label className="block text-[11px] font-semibold text-slate-700 mb-1">
              Staff Email
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="tpa@eye7.in"
              className="w-full px-3 py-2 text-xs bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0F4C5C]"
            />
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-700 mb-1">
              Password
            </label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full px-3 py-2 text-xs bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0F4C5C]"
            />
          </div>

          {error && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-lg bg-[#0F4C5C] hover:bg-[#0A3642] text-white text-xs font-semibold flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50 transition"
          >
            <KeyRound className="w-3.5 h-3.5" />
            {loading ? "Signing In..." : "Sign In to Staff Command Center"}
          </button>
        </form>

        {/* 1-Click Demo Credentials for Live Leadership Pitch */}
        {clinicSlug === "eye7" ? (
          <div className="space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 text-center">
              1-Click Pitch Demo Sign-In (Password: Eye7@2026)
            </div>
            <div className="grid grid-cols-1 gap-2">
              {QUICK_ACCOUNTS.map((acc) => {
                const Icon = acc.icon;
                return (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={loading}
                    onClick={() => {
                      setEmail(acc.email);
                      setPassword("Eye7@2026");
                      performLogin(acc.email, "Eye7@2026");
                    }}
                    className="flex items-center justify-between px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white hover:border-[#0F4C5C] hover:bg-teal-50/40 transition text-left cursor-pointer"
                  >
                    <div className="flex items-center gap-2.5">
                      <div className="w-8 h-8 rounded-lg bg-teal-50 text-[#0F4C5C] flex items-center justify-center">
                        <Icon className="w-4 h-4" />
                      </div>
                      <div>
                        <div className="text-xs font-bold text-slate-900">{acc.label}</div>
                        <div className="text-[11px] text-slate-500">{acc.sub}</div>
                      </div>
                    </div>
                    <span className="text-[11px] font-semibold text-[#0F4C5C]">
                      Sign In →
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="text-center text-[11px] text-slate-600 bg-slate-50 p-3 rounded-lg border border-slate-200 space-y-1">
            <div>
              Hospital Admin:{" "}
              <code className="font-mono font-semibold">
                {clinicSlug === "vision-plus-noida" ? "admin@visionplus.in" : `admin@${clinicSlug}.in`}
              </code>
            </div>
            <div>
              TPA Desk:{" "}
              <code className="font-mono font-semibold">{defaultEmail}</code> • Password:{" "}
              <code className="font-mono">Eye7@2026</code>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
