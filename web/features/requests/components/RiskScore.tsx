// "How it's scored": impact × likelihood = score, and the factors and floors behind it, all from code.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { ShowMore } from "@/ui/show-more";
import { factorLabel, floorName } from "../helpers";
import type { Risk } from "../schemas";

export function RiskScore({ risk: r }: { risk: Risk }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>How it&apos;s scored</CardTitle>
      </CardHeader>
      <CardBody>
        <p>
          Impact {r.impact} × likelihood {r.likelihood} = {r.score}, which is {r.label}.
        </p>
        <ShowMore label="Show the factors">
          <ul className="grid">
            {r.drivers.map((d) => (
              <li
                key={d.factor}
                className="border-hairline grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 border-b py-2 last:border-b-0"
              >
                <span className="font-medium">{factorLabel(d.factor)}</span>
                <span className="tabular-nums">{d.score} of 5</span>
                <span className="text-meta text-ink-muted col-span-2">{d.evidence}</span>
              </li>
            ))}
            {r.floors.map((f) => (
              <li
                key={f.floor}
                className="border-hairline grid gap-0.5 border-b py-2 last:border-b-0"
              >
                <span className="font-medium">
                  {floorName(f.floor)}: at least {f.at_least}
                </span>
                <span className="text-meta text-ink-muted">
                  {f.reason}
                  {f.area &&
                    ". It brings its department in to sign, if one in the project matches it."}
                </span>
              </li>
            ))}
          </ul>
        </ShowMore>
      </CardBody>
    </Card>
  );
}
