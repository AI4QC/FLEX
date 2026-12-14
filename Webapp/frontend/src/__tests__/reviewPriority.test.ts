import { describe, expect, it } from "vitest";
import { publishedPriority } from "../pages/ReviewResults";

const complete = {
  blinded: false,
  is_open: false,
  n_items: 2,
  n_reviewers_submitted: 5,
  items: [
    { n_reviewers: 5, withheld: false, mean_overall_priority: 2.6 },
    { n_reviewers: 5, withheld: false, mean_overall_priority: 3.4 },
  ],
};

describe("Published testing priority", () => {
  it("weights candidate means equally", () => {
    expect(publishedPriority(complete)).toBeCloseTo(3);
  });

  it.each([
    { blinded: true },
    { is_open: true },
    { n_items: 3 },
    { n_reviewers_submitted: 6 },
    { n_items: 0, items: [] },
    { items: [complete.items[0], { n_reviewers: 5, withheld: true, mean_overall_priority: 2 }] },
    { items: [complete.items[0], { n_reviewers: 5, withheld: false, mean_overall_priority: null }] },
  ])("hides the mean for blinded, active or incomplete results (%j)", (patch) => {
    expect(publishedPriority({ ...complete, ...patch })).toBeNull();
  });
});
