import { describe, it, expect } from "vitest";
import { rs, initials } from "./format";
describe("format", () => {
  it("formats rupees", () => expect(rs(1500)).toMatch(/1,500/));
  it("makes initials", () => expect(initials("Sarmad Usman")).toBe("SU"));
});
