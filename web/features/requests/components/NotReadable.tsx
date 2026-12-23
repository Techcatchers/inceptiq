// Impact until the code graph exists (ADR 0004 §10 row 3): "Not readable yet", with no
// files, no diff and no sign-off cards. Nothing is guessed. Once the code is explored, Impact keeps one
// for what lies outside the code (ADR 0007: code connections only).
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";

const BODY = {
  impact:
    "The files and functions this change touches, and who owns them, show here once INCEPTIQ has indexed the connected repositories. Until then nothing is guessed, and code owners don't sign.",
  beyond_code:
    "Database tables, segments and anything else outside the code: this stage reads code connections only, for now.",
};

export function NotReadable({ what }: { what: keyof typeof BODY }) {
  return (
    <Card variant="muted">
      <CardHeader>
        <CardTitle>Not readable yet</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">{BODY[what]}</p>
        <p className="text-meta text-ink-muted">
          Connections are in <TextLink href="/integrations/">Integrations</TextLink>.
        </p>
      </CardBody>
    </Card>
  );
}
