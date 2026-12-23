import { Suspense, type ReactNode } from "react";
import { AppFrame } from "@/features/app-frame/components/AppFrame";
import { ProjectBanner } from "@/features/integrations/components/ProjectBanner";

// Every app screen sits in the one frame: the top bar over a surface page (approved screen 2), with
// the project's reconnect banner under it (approved OAuth delta, screen 5). The banner reads the query
// string, which a static export needs inside a Suspense boundary (PRD 12 §5); it has no fallback.
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <AppFrame
      banner={
        <Suspense fallback={null}>
          <ProjectBanner />
        </Suspense>
      }
    >
      {children}
    </AppFrame>
  );
}
