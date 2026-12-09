import assert from "node:assert/strict";
import { test } from "node:test";
import { CONTRACTS_PACKAGE } from "./index.ts";

test("package exports load", () => {
  assert.equal(CONTRACTS_PACKAGE, "@shipyard/contracts");
});
