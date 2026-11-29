import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";

beforeEach(() => {
  Element.prototype.scrollIntoView = () => {};
  Element.prototype.scrollTo = () => {};
  window.scrollTo = () => {};
});

afterEach(() => {
  cleanup();
  localStorage.clear();
  window.location.hash = "";
});

URL.createObjectURL ??= () => "blob:none";
URL.revokeObjectURL ??= () => {};
