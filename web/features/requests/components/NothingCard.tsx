// For you with nothing to do (approved empty state): "Nothing waiting for you".
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";

export function NothingCard({ focus }: { focus: boolean }) {
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <CardTitle>Nothing waiting for you</CardTitle>
      </CardHeader>
      <CardBody>
        <p>Questions and sign-offs routed to you show up here the moment they&apos;re asked.</p>
      </CardBody>
    </Card>
  );
}
