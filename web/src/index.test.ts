import assert from "node:assert/strict";
import { test } from "node:test";
import { contractsSource } from "./index.ts";

test("web resolves the workspace contracts package", () => {
  assert.equal(contractsSource, "@shipyard/contracts");
});
