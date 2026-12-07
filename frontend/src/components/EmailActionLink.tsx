import { Check, Copy, ExternalLink } from "lucide-react";
import { useState } from "react";

interface EmailActionLinkProps {
  email: string;
  className?: string;
}

export function EmailActionLink({ email, className = "" }: EmailActionLinkProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(email);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard failure in restricted contexts
    }
  };

  return (
    <span className={`inline-flex min-w-0 items-center gap-1 ${className}`}>
      <button
        type="button"
        onClick={() => void handleCopy()}
        title="Нажмите, чтобы скопировать email"
        className="inline-flex min-w-0 items-center gap-1 truncate font-medium text-[var(--text)] hover:text-[var(--c-link)]"
      >
        <span className="truncate">{copied ? `Скопировано: ${email}` : email}</span>
        {copied ? (
          <Check className="h-3 w-3 shrink-0 text-[var(--c-green)]" />
        ) : (
          <Copy className="h-3 w-3 shrink-0 text-[var(--text-dim)]" />
        )}
      </button>
      <a
        href={`mailto:${email}`}
        title="Открыть в почтовом клиенте (если настроен на устройстве)"
        aria-label={`Написать на ${email} через почтовый клиент`}
        className="shrink-0 rounded p-0.5 text-[var(--text-dim)] transition hover:text-[var(--c-link)]"
      >
        <ExternalLink className="h-2.5 w-2.5" />
      </a>
    </span>
  );
}
