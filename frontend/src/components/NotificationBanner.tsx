import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

export interface NotificationState {
  type: "success" | "error" | "info";
  title: string;
  message: string;
}

interface NotificationBannerProps {
  notification: NotificationState | null;
  onDismiss: () => void;
}

export function NotificationBanner({ notification, onDismiss }: NotificationBannerProps) {
  if (!notification) return null;

  const styleMap = {
    success: "border-emerald-500/40 bg-emerald-500/10 text-emerald-200",
    error: "border-rose-500/40 bg-rose-500/10 text-rose-200",
    info: "border-indigo-500/40 bg-indigo-500/10 text-indigo-200",
  };

  const Icon =
    notification.type === "success"
      ? CheckCircle2
      : notification.type === "error"
        ? AlertCircle
        : Info;

  return (
    <div
      role="alert"
      className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${styleMap[notification.type]}`}
    >
      <div className="flex items-start gap-2.5">
        <Icon className="mt-0.5 h-4 w-4 shrink-0" />
        <div>
          <p className="font-semibold">{notification.title}</p>
          <p className="opacity-90">{notification.message}</p>
        </div>
      </div>
      <button
        type="button"
        onClick={onDismiss}
        className="rounded p-1 opacity-75 transition hover:bg-white/10 hover:opacity-100"
        aria-label="Dismiss notification"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
