"use client";

import { KeyRoundIcon } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ByokCredentials } from "@/lib/api";
import { clearByok, loadByok, maskKey, saveByok } from "@/lib/byok";
import type { LlmProvider } from "@/lib/types";

const PROVIDERS: { value: LlmProvider; label: string }[] = [
  { value: "claude", label: "Anthropic Claude" },
  { value: "gemini", label: "Google Gemini" },
  { value: "groq", label: "Groq" },
];

/** Current BYOK credentials, kept in sync across components. */
export function useByok(): ByokCredentials | null {
  const [value, setValue] = useState<ByokCredentials | null>(null);
  useEffect(() => {
    const sync = () => setValue(loadByok());
    sync();
    window.addEventListener("wc-byok", sync);
    return () => window.removeEventListener("wc-byok", sync);
  }, []);
  return value;
}

export function ByokDialog({ trigger }: { trigger?: React.ReactElement }) {
  const current = useByok();
  const [open, setOpen] = useState(false);
  const [provider, setProvider] = useState<LlmProvider>("claude");
  const [key, setKey] = useState("");

  function onOpenChange(next: boolean) {
    setOpen(next);
    if (next) {
      setProvider(current?.provider ?? "claude");
      setKey("");
    }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    if (!key.trim()) return;
    saveByok({ provider, key: key.trim() });
    setOpen(false);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger
        render={
          trigger ?? (
            <Button type="button" variant="outline" size="sm">
              <KeyRoundIcon />
              {current
                ? `Own key: ${current.provider} ${maskKey(current.key)}`
                : "Use your own key"}
            </Button>
          )
        }
      />
      <DialogContent className="sm:max-w-md">
        <form onSubmit={save} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Use your own LLM key</DialogTitle>
            <DialogDescription>
              Optional. Without a key the report uses this site&apos;s free quota (a few reports a
              day). Your key stays in this browser tab only (sessionStorage), is sent with your job,
              used once and never stored or logged by the server.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-2">
            <Label htmlFor="byok-provider">Provider</Label>
            <select
              id="byok-provider"
              value={provider}
              onChange={(event) => setProvider(event.target.value as LlmProvider)}
              className="border-input bg-background h-9 rounded-lg border px-2 text-sm"
            >
              {PROVIDERS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-2">
            <Label htmlFor="byok-key">API key</Label>
            <Input
              id="byok-key"
              type="password"
              autoComplete="off"
              spellCheck={false}
              placeholder={current ? maskKey(current.key) : "Paste your key"}
              value={key}
              onChange={(event) => setKey(event.target.value)}
            />
          </div>
          <DialogFooter className="gap-2">
            {current && (
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  clearByok();
                  setOpen(false);
                }}
              >
                Remove key
              </Button>
            )}
            <Button type="submit" disabled={!key.trim()}>
              Save for this tab
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
