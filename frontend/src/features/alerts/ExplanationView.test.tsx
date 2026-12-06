import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderWithProviders } from "../../test/render";
import type { Explanation } from "../../types/api";
import { DEVIATION_CAP, ExplanationView, formatContribution } from "./ExplanationView";

describe("formatContribution", () => {
  it("keeps small attributions precise", () => {
    expect(formatContribution(0.21, false)).toBe("+0.210");
    expect(formatContribution(-0.05, false)).toBe("−0.050");
  });

  it("uses compact notation for large deviations and marks capped ones", () => {
    expect(formatContribution(833, false)).toBe("+833.0");
    expect(formatContribution(12_345, false)).toMatch(/^\+12\.3K$/);
    expect(formatContribution(DEVIATION_CAP, true)).toMatch(/^≥ \+1M$/);
  });
});

describe("ExplanationView", () => {
  it("explains capped baseline deviations instead of printing the raw cap", () => {
    const explanation = {
      method: "baseline_deviation",
      method_family: "heuristic",
      target_label: "DDoS",
      units: "robust_z",
      top_features: [
        { feature: "active_mean", value: 833, contribution: DEVIATION_CAP, direction: "above_baseline", baseline: 0 },
        { feature: "flow_duration", value: 5000, contribution: 42.5, direction: "above_baseline", baseline: 100 },
      ],
      reason_codes: [],
      disclaimer: "Decision support only.",
    } as unknown as Explanation;
    renderWithProviders(<ExplanationView explanation={explanation} />);
    expect(screen.getByText(/^≥ \+1M$/)).toBeInTheDocument();
    expect(screen.queryByText(/1,000,000/)).not.toBeInTheDocument();
    expect(screen.getByText(/score hit its cap/)).toBeInTheDocument();
  });
});
