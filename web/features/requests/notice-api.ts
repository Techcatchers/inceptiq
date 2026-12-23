// Follow-up notices through the typed client (ADR 0015 §13). Every route is open to viewers: a notice
// is personal, and the handler checks it's the caller's. Seen ignores IDs that aren't the caller's, so a
// stale list never fails; dismiss and restore (Undo) are 204, or 404 for another person's notice. Undo
// is a POST, not a DELETE: the access gate lets viewers through on POST only.
import { z } from "zod";
import { api, apiSend } from "@/lib/api/client";
import { NoticeItem } from "./notice-schemas";

export const fetchNotices = (pid: string) =>
  api(`/api/notices?project_id=${encodeURIComponent(pid)}`, z.array(NoticeItem));

export const markNoticesSeen = (ids: number[]) =>
  apiSend("/api/notices/seen", { method: "POST", body: { ids } });

export const dismissNotice = (id: number, undo: boolean) =>
  apiSend(`/api/notices/${String(id)}/${undo ? "restore" : "dismiss"}`, { method: "POST" });
