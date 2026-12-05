"use client";

import { useState } from "react";
import { Lock, ShieldCheck } from "lucide-react";

interface AuthPanelProps {
  onLogin: (email: string, password: string) => Promise<unknown>;
  onRegister: (payload: {
    email: string;
    password: string;
    full_name: string;
    organization_name: string;
  }) => Promise<unknown>;
  onError: (message: string) => void;
}

export function AuthPanel({ onLogin, onRegister, onError }: AuthPanelProps) {
  const [mode, setMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      if (mode === "login") {
        await onLogin(email, password);
      } else {
        await onRegister({
          email,
          password,
          full_name: fullName,
          organization_name: organizationName,
        });
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto mt-10 max-w-md rounded-2xl border border-slate-800 bg-slate-900/80 p-6 shadow-xl">
      <div className="mb-5 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500/20 text-indigo-300">
          <ShieldCheck className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-lg font-semibold text-white">Organization Workspace Access</h1>
          <p className="text-xs text-slate-400">
            JWT-authenticated, organization-isolated agent orchestration
          </p>
        </div>
      </div>

      <div className="mb-5 grid grid-cols-2 rounded-lg border border-slate-800 bg-slate-950 p-1 text-xs font-medium">
        <button
          type="button"
          onClick={() => setMode("register")}
          className={`rounded-md py-1.5 transition ${
            mode === "register" ? "bg-brand-600 text-white" : "text-slate-400 hover:text-slate-200"
          }`}
        >
          Create Organization
        </button>
        <button
          type="button"
          onClick={() => setMode("login")}
          className={`rounded-md py-1.5 transition ${
            mode === "login" ? "bg-brand-600 text-white" : "text-slate-400 hover:text-slate-200"
          }`}
        >
          Sign In
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        {mode === "register" && (
          <>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Full Name</label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Jane Architect"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Organization Name
              </label>
              <input
                type="text"
                required
                minLength={2}
                value={organizationName}
                onChange={(e) => setOrganizationName(e.target.value)}
                placeholder="Acme Digital"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
              />
            </div>
          </>
        )}

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">Work Email</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="architect@acme.com"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-300">Password</label>
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Minimum 8 characters"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none"
          />
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-brand-500 disabled:opacity-50"
        >
          <Lock className="h-4 w-4" />
          {submitting
            ? "Authenticating..."
            : mode === "register"
              ? "Create Workspace & Continue"
              : "Sign In"}
        </button>
      </form>
    </div>
  );
}
