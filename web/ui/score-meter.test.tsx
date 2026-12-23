import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { levelWords, ScoreMeter } from "./score-meter";

describe("ScoreMeter", () => {
  it("says the score and its level in words, never by the pips alone", () => {
    render(<ScoreMeter mean={3} scores={[3, 3]} />);
    expect(screen.getByText("3 of 4")).toBeInTheDocument();
    expect(screen.getByText("Mostly right")).toBeInTheDocument();
  });

  it("names both orders' scores when they differ", () => {
    expect(levelWords([3, 4])).toBe("the two orders gave 3 and 4");
    expect(levelWords([4])).toBe("Right");
    expect(levelWords([0, 0])).toBe("Wrong");
  });
});
