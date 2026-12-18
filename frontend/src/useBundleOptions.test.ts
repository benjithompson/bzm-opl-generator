// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { merged, useBundleOptions } from "./useBundleOptions";

afterEach(cleanup);

test("a patch that changes nothing keeps the object", () => {
  const o = { namespace: "blazemeter", proxy: null };
  expect(merged(o, { namespace: "blazemeter" })).toBe(o);
  expect(merged(o, {})).toBe(o);
  expect(merged(o, null)).toBe(o);
  expect(merged(o, { namespace: "other" })).toEqual({ namespace: "other", proxy: null });
});

test("set and patch keep the options identity when the value is already there", () => {
  const { result } = renderHook(() => useBundleOptions());
  const before = result.current.options;
  act(() => { result.current.set("namespace", "blazemeter"); });
  expect(result.current.options).toBe(before);
  act(() => { result.current.patch({ namespace: "x" }); });
  expect(result.current.options).not.toBe(before);
  expect(result.current.options.namespace).toBe("x");
});

test("a proxy with every field emptied is no proxy at all", () => {
  const { result } = renderHook(() => useBundleOptions());
  act(() => { result.current.setProxy("http", "http://p:3128"); });
  expect(result.current.options.proxy).toEqual({ http: "http://p:3128" });
  act(() => { result.current.setProxy("http", ""); });
  expect(result.current.options.proxy).toBeNull();
});

test("defaults fill only what is not set", () => {
  const { result } = renderHook(() => useBundleOptions());
  act(() => { result.current.applyDefaults({ namespace: "d", output_format: "manifests" }); });
  expect(result.current.options).toEqual({ namespace: "blazemeter", output_format: "manifests" });
});

/** A profile file; jsdom's Blob has no text(), so it is supplied. */
const profileFile = (body: string) => Object.assign(
  new File([body], "profile.json", { type: "application/json" }),
  { text: async () => body });

test("an import keeps the agent's credential and identity, and works the groups out again", async () => {
  const { result } = renderHook(() => useBundleOptions());
  act(() => {
    result.current.patch({ auth_token: "tok", ship_id: "s-1", namespace: "a" });
    result.current.setGrpOn((g) => ({ ...g, registry: true }));
  });
  const errors: string[] = [];
  await act(async () => {
    result.current.importProfile(
      profileFile(JSON.stringify({ namespace: "b", auth_token: "other", ship_id: "s-9" })),
      (m) => errors.push(m));
  });
  expect(result.current.options).toMatchObject(
    { namespace: "b", auth_token: "tok", ship_id: "s-1" });
  expect(result.current.grpOn.registry).toBe(false);
  expect(errors).toEqual([""]);
});

test("an import that is not a JSON object is refused by name and changes nothing", async () => {
  const { result } = renderHook(() => useBundleOptions());
  const before = result.current.options;
  const errors: string[] = [];
  for (const body of ["not json", "[1, 2]"]) {
    await act(async () => {
      result.current.importProfile(profileFile(body), (m) => errors.push(m));
    });
  }
  expect(result.current.options).toBe(before);
  expect(errors).toEqual([
    "profile.json is not a profile: it must be a JSON object.",
    "profile.json is not a profile: it must be a JSON object.",
  ]);
});
