"use client";

// A search box's text, sent on after a 300 ms pause (DESIGN.md: Knowledge base's Browse, Requests), so each
// keystroke doesn't fetch. `sent` is what the URL holds now; when it changes from outside (Back, a
// link), the box takes it. What the box sent itself never overwrites what's been typed since.
import { useEffect, useEffectEvent, useState } from "react";

const PAUSE_MS = 300;

export function useSearchText(sent: string, send: (text: string) => void) {
  const [text, setText] = useState(sent);
  const [seen, setSeen] = useState(sent);
  const [own, setOwn] = useState<string | null>(null);
  if (seen !== sent) {
    setSeen(sent);
    if (sent.trim() !== own?.trim() && text.trim() !== sent.trim()) setText(sent);
  }
  const fire = useEffectEvent(() => {
    setOwn(text);
    send(text);
  });
  useEffect(() => {
    if (text.trim() === sent.trim()) return;
    const timer = setTimeout(fire, PAUSE_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [text, sent]);
  return [text, setText] as const;
}
