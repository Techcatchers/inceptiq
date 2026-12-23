// The request and reply boxes' keys: Enter sends, Shift+Enter is a new line, and Enter while an input
// method composes a character is left alone.
import type { KeyboardEvent } from "react";

export const enterSends = (send: () => void) => (event: KeyboardEvent<HTMLTextAreaElement>) => {
  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
    event.preventDefault();
    send();
  }
};
