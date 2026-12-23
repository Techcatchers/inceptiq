"use client";

// Built-in sign-in, on INCEPTIQ's ui/ components.
import { useState, type SubmitEvent } from "react";
import { Button } from "@/ui/button";
import { Card } from "@/ui/card";
import { Input, Label, TextField } from "@/ui/text-field";

interface LoginFormProps {
  onSubmit: (username: string, password: string) => Promise<string | null>;
}

export function LoginForm({ onSubmit }: LoginFormProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    try {
      setError(await onSubmit(username, password));
    } catch {
      setError("Sign-in failed. Check your connection and try again.");
    }
    setPending(false);
  }

  return (
    <main className="bg-canvas flex min-h-screen items-center justify-center">
      <Card className="w-full max-w-sm p-6">
        <form onSubmit={(event) => void handleSubmit(event)} className="flex flex-col gap-3">
          <h1 className="text-title text-ink font-semibold">Sign in</h1>
          <p className="text-meta text-ink-muted">Use your assigned credentials.</p>
          <TextField value={username} onChange={setUsername} autoComplete="username" isRequired>
            <Label>Username</Label>
            <Input />
          </TextField>
          <TextField
            type="password"
            value={password}
            onChange={setPassword}
            autoComplete="current-password"
            isRequired
          >
            <Label>Password</Label>
            <Input />
          </TextField>
          {error && (
            <p role="alert" className="text-meta text-danger">
              {error}
            </p>
          )}
          <Button type="submit" variant="primary" isDisabled={pending} className="w-full">
            {pending ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </Card>
    </main>
  );
}
