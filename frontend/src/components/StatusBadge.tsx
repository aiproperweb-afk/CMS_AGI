import { statusColorClass } from "@/lib/formatters";

interface StatusBadgeProps {
  value: string;
  label?: string;
}

export function StatusBadge({ value, label }: StatusBadgeProps) {
  const display = label ?? value.replace(/_/g, " ");
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${statusColorClass(value)}`}
    >
      {display}
    </span>
  );
}
