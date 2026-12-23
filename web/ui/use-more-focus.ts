"use client";

// Show more over server pages (ui/row-list-more's rule; Browse, Decisions and Requests): after the next page arrives, focus moves to
// the first new row's link. Rows carry `data-row={index}` inside `list`. A failed page, or a new
// filter (`resetOn`), drops the pending move, so a later list never steals the focus.
import { useEffect, useRef, type RefObject } from "react";

export function useMoreFocus(
  list: RefObject<HTMLElement | null>,
  count: number,
  { failed, resetOn }: { failed: boolean; resetOn: string },
) {
  const focusAt = useRef<number | null>(null);
  useEffect(() => {
    focusAt.current = null;
  }, [resetOn]);
  useEffect(() => {
    if (failed) focusAt.current = null;
  }, [failed]);
  useEffect(() => {
    const at = focusAt.current;
    if (at === null) return;
    const link = list.current?.querySelector<HTMLElement>(`[data-row="${String(at)}"] a`);
    if (!link) return;
    focusAt.current = null;
    link.focus();
  }, [list, count]);
  /** Call as the next page is asked for, with the index its first row will have. */
  return (at: number) => {
    focusAt.current = at;
  };
}
