// The decision page's last card: what retiring and superseding do, then Supersede (only when a later
// decision on the key exists) and Retire, both secondary, in its footer.
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";

export function RetireCard({
  department,
  canSupersede,
  onOpen,
}: {
  department: string | null;
  canSupersede: boolean;
  onOpen: (mode: "retire" | "supersede") => void;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Retire or supersede</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[64ch]">
          Retiring stops reuse, so the next request asks {department ?? "its department"} again.
          Superseding points it at a later decision on the same key. Both need a reason, which stays
          on the history. Neither changes the answer itself.
        </p>
      </CardBody>
      <CardFooter className="justify-start">
        {canSupersede && (
          <Button
            variant="secondary"
            onPress={() => {
              onOpen("supersede");
            }}
          >
            Supersede
          </Button>
        )}
        <Button
          variant="secondary"
          onPress={() => {
            onOpen("retire");
          }}
        >
          Retire
        </Button>
      </CardFooter>
    </Card>
  );
}
