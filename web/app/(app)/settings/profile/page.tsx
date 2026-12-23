import type { Metadata } from "next";
import { ProfilePage } from "@/features/profile/components/ProfilePage";

export const metadata: Metadata = { title: "Business profile · INCEPTIQ" };

export default function Page() {
  return <ProfilePage />;
}
