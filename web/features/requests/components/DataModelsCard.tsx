// "Data models": the doctype files the index matched
// to the request's terms, by rank, each with why it matched; the 4th on behind Show more. LowerCard's
// compact ruled list, not FileCard's: no chips, no rank, no copy button. The list is the index's, so it
// shows while LOGIQ reads; with nothing found, a muted one-liner says the index looked.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { ShowMore } from "@/ui/show-more";
import { byRank, count, repoName } from "../impact";
import type { DataModel, Impact } from "../impact-schemas";
import { DataModelRow } from "./DataModelRow";

const SHOWN = 3;

export function DataModelsCard({ impact }: { impact: Impact }) {
  const models = byRank(impact, impact.data_models);
  if (models.length === 0) {
    return (
      <Card variant="muted">
        <CardHeader>
          <CardTitle>Data models</CardTitle>
          <span className="text-meta text-ink-muted ml-auto">None found</span>
        </CardHeader>
        <CardBody>
          <p className="max-w-[62ch]">
            The index matched no doctype file to this request&apos;s terms.
          </p>
        </CardBody>
      </Card>
    );
  }
  const repos = new Set(models.map((m) => m.object));
  const [only] = repos;
  const one = repos.size === 1 && only !== undefined;
  const rows = (list: DataModel[]) =>
    list.map((model) => (
      <DataModelRow
        key={`${model.object}:${model.path}`}
        model={model}
        impact={impact}
        badge={!one}
      />
    ));
  const rest = models.length - SHOWN;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Data models</CardTitle>
        <span className="text-meta text-ink-muted ml-auto">
          {count(models.length, "file")}
          {one && ` in ${repoName(only)}`}
        </span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          Doctype files the index matched to the request&apos;s terms. They define the fields a
          change may need. LOGIQ doesn&apos;t read them.
        </p>
        <ul aria-label="Data models, by rank" className="grid">
          {rows(models.slice(0, SHOWN))}
        </ul>
        {rest > 0 && (
          <ShowMore label={`Show ${String(rest)} more`} className="border-hairline border-t pt-3">
            <ul aria-label="More data models, by rank" className="grid">
              {rows(models.slice(SHOWN))}
            </ul>
          </ShowMore>
        )}
      </CardBody>
    </Card>
  );
}
