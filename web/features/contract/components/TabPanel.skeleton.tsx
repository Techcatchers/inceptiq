// A tab's cards while the contract loads, shaped as the tab the URL names: the matrix for
// Conformance, the flow for Overview, plain cards for the rest. Pure markup.
import { Card, CardBody, CardHeader } from "@/ui/card";
import { ConformanceMatrixSkeleton } from "@/ui/conformance-matrix.skeleton";
import { Skeleton } from "@/ui/skeleton";
import { FlowCardSkeleton } from "@/ui/flow-card.skeleton";
import type { ContractTab } from "../helpers";

const LINES = ["w-11/12", "w-4/5", "w-2/3"];

const PLAIN_CARD = (
  <Card>
    <CardHeader>
      <Skeleton className="h-5 w-48 rounded-sm" />
    </CardHeader>
    <CardBody>
      {LINES.map((w) => (
        <Skeleton key={w} className={`h-4 ${w} rounded-sm`} />
      ))}
    </CardBody>
  </Card>
);

export function TabPanelSkeleton({ tab }: { tab: ContractTab }) {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      {PLAIN_CARD}
      {tab === "conformance" && (
        <Card>
          <CardBody className="px-0">
            <ConformanceMatrixSkeleton />
          </CardBody>
        </Card>
      )}
      {tab === "overview" && <FlowCardSkeleton />}
      {PLAIN_CARD}
    </div>
  );
}
