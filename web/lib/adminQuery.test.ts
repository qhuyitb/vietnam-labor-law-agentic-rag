import assert from "node:assert/strict";
import { test } from "node:test";

import { readFilters, safeAdminNext, writeFilters, type FieldSpec } from "./adminQuery.ts";

const defaults = { page: 1, outcome: "", days: 7 };
const spec: Record<keyof typeof defaults, FieldSpec> = {
  page: { kind: "int", min: 1 },
  outcome: { kind: "enum", values: ["answered", "no_basis"] },
  days: { kind: "enum", values: ["7", "30"] },
};

test("giá trị sai hoặc lạ về mặc định", () => {
  assert.deepEqual(readFilters(new URLSearchParams("page=abc&outcome=xyz&days=30"), defaults, spec), {
    page: 1,
    outcome: "",
    days: 30,
  });
  assert.deepEqual(readFilters(new URLSearchParams("days=999&page=0"), defaults, spec), defaults);
  assert.deepEqual(readFilters(new URLSearchParams("page=3&outcome=no_basis"), defaults, spec), {
    page: 3,
    outcome: "no_basis",
    days: 7,
  });
});

test("kiểu string, bool, date", () => {
  const d = { q: "", flag: false, from: "" };
  const s: Record<keyof typeof d, FieldSpec> = {
    q: { kind: "string" },
    flag: { kind: "bool" },
    from: { kind: "date" },
  };
  assert.deepEqual(readFilters(new URLSearchParams("q=a+b&flag=true&from=2026-11-01"), d, s), {
    q: "a b",
    flag: true,
    from: "2026-11-01",
  });
  assert.deepEqual(readFilters(new URLSearchParams("flag=1&from=01/11/2026"), d, s), d);
});

test("writeFilters bỏ khóa bằng mặc định", () => {
  assert.equal(writeFilters({ page: 1, q: "a b" }, { page: 1, q: "" }), "?q=a+b");
  assert.equal(writeFilters({ page: 1 }, { page: 1 }), "");
  assert.equal(writeFilters({ page: 2, flag: true }, { page: 1, flag: false }), "?page=2&flag=true");
});

test("round-trip", () => {
  const d = { page: 1, q: "", flag: false };
  const s: Record<keyof typeof d, FieldSpec> = {
    page: { kind: "int", min: 1 },
    q: { kind: "string" },
    flag: { kind: "bool" },
  };
  const f = { page: 4, q: "nghỉ phép & lương", flag: true };
  const url = writeFilters(f, d);
  assert.deepEqual(readFilters(new URLSearchParams(url.slice(1)), d, s), f);
});

test("safeAdminNext chỉ nhận đường trong khu quản trị", () => {
  assert.equal(safeAdminNext(null), "/admin");
  assert.equal(safeAdminNext(""), "/admin");
  assert.equal(safeAdminNext("//evil.com"), "/admin");
  assert.equal(safeAdminNext("https://evil.com/admin"), "/admin");
  assert.equal(safeAdminNext("/hoi-dap"), "/admin");
  assert.equal(safeAdminNext("/administrator"), "/admin");
  assert.equal(safeAdminNext("/admin/login"), "/admin");
  assert.equal(safeAdminNext("/admin/\\evil.com"), "/admin");
  assert.equal(safeAdminNext("/admin"), "/admin");
  assert.equal(safeAdminNext("/admin/users?page=2"), "/admin/users?page=2");
  assert.equal(safeAdminNext("/admin?days=30"), "/admin?days=30");
});
