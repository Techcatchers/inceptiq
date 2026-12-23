// One catalog entry as a store tile. An installed plugin's capabilities come from its manifest (data,
// not copy), named in the catalog's words ("Issues", "Later"); the rest from the catalog. The footer says what this project can do with it.
import { Badge } from "@/ui/badge";
import { Chip } from "@/ui/chip";
import { Code, Contact, Database, Monitor, Ticket } from "@/ui/icons";
import { StoreTile } from "@/ui/store-tile";
import type { Project } from "@/features/profile/api";
import type { Connection, Manifest } from "../api";
import { CATEGORIES, type CatalogEntry } from "../catalog";
import { capsFromManifest } from "../helpers";
import { withCatalogCaps } from "../tickets-helpers";
import { TileFooter } from "./TileFooter";

const ICONS = {
  code: Code,
  tickets: Ticket,
  crm: Contact,
  planning: Monitor,
  database: Database,
};

interface Props {
  entry: CatalogEntry;
  manifest: Manifest | undefined;
  project: Project | null;
  /** The project's connection to this plugin, if any. */
  connection: Connection | undefined;
  isAdmin: boolean;
}

function badgeFor(entry: CatalogEntry) {
  if (entry.arrival === "roadmap") return <Badge>Roadmap</Badge>;
  return <Badge>First party</Badge>;
}

export function CatalogTile({ entry, manifest, project, connection, isAdmin }: Props) {
  const category = CATEGORIES.find((c) => c.id === entry.category)?.label ?? entry.category;
  return (
    <StoreTile
      icon={ICONS[entry.category]}
      name={entry.name}
      meta={
        <>
          {category} ·{" "}
          {entry.arrival === "roadmap" ? "roadmap" : <code translate="no">{entry.id}</code>}
        </>
      }
      badge={badgeFor(entry)}
      description={entry.description}
      caps={
        manifest ? withCatalogCaps(capsFromManifest(manifest.capabilities), entry.caps) : entry.caps
      }
      auth={entry.auth}
      variant={entry.arrival}
      footer={
        entry.arrival === "roadmap" ? (
          <Chip>Coming soon</Chip>
        ) : (
          <TileFooter
            entry={entry}
            manifest={manifest}
            connection={connection}
            project={project}
            isAdmin={isAdmin}
          />
        )
      }
    />
  );
}
