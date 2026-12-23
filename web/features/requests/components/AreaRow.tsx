"use client";

// One area (DESIGN.md area row): an li on the shared grid, its label an h3, the server's rolled-up
// state in the state column, one line under the label (the Explorer's note that set the state, as
// written; before one does, the Linker's why), then Show the code, which opens the area's code under
// the row. Open hides the line: the same words lead its first function row. Nothing is in the URL.
import { useState } from "react";
import { StateMark, type StateKind } from "@/ui/state-mark";
import { ROW_GRID, STATE_CELL, TEXT_CELL } from "../area-grid";
import { areaNote, type AreaFile } from "../impact";
import type { Area, Impact } from "../impact-schemas";
import { AreaCode } from "./AreaCode";
import { ShowTheCode } from "./ShowTheCode";

export function AreaRow({
  area,
  files,
  id,
  impact,
  crId,
  mark,
}: {
  area: Area;
  files: AreaFile[];
  /** Unique on the page: the code's id hangs off it. */
  id: string;
  impact: Impact;
  crId: string;
  /** In place of the area's state while LOGIQ reads, or when it couldn't. */
  mark?: StateKind;
}) {
  const [open, setOpen] = useState(false);
  const note = mark ? area.why : areaNote(area, files);
  const code = `${id}-code`;
  return (
    <li data-area={id} className="border-hairline border-t">
      <div className={ROW_GRID}>
        <h3 className={`font-medium text-balance ${TEXT_CELL}`}>{area.label}</h3>
        <StateMark kind={mark ?? area.state} className={STATE_CELL} />
        {!open && <p className={`text-ink-muted max-w-[62ch] text-pretty ${TEXT_CELL}`}>{note}</p>}
        {files.length > 0 && (
          <div className={TEXT_CELL}>
            <ShowTheCode
              label={area.label}
              files={files}
              controls={code}
              open={open}
              onToggle={() => {
                setOpen(!open);
              }}
            />
          </div>
        )}
      </div>
      {files.length > 0 && (
        <AreaCode id={code} files={files} impact={impact} crId={crId} hidden={!open} />
      )}
    </li>
  );
}
