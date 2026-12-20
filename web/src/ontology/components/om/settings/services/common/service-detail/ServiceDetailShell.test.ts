import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import ServiceDetailShell from "./ServiceDetailShell.vue";

describe("ServiceDetailShell", () => {
  it("keeps the default document-scrolling layout for existing detail pages", () => {
    const wrapper = mount(ServiceDetailShell, {
      slots: {
        default: "content",
      },
    });

    expect(wrapper.get("main").classes()).toContain("overflow-y-auto");
    expect(wrapper.get("main > div").classes()).toContain("min-h-full");
  });

  it("provides a bounded height chain without a page scrollbar when contained", () => {
    const wrapper = mount(ServiceDetailShell, {
      props: {
        contained: true,
      },
      slots: {
        default: "content",
      },
    });

    expect(wrapper.get("main").classes()).toContain("overflow-hidden");
    expect(wrapper.get("main > div").classes()).toEqual(
      expect.arrayContaining(["h-full", "min-h-0"])
    );
    expect(wrapper.get("section").classes()).toEqual(expect.arrayContaining(["flex-1", "min-h-0"]));
  });
});
