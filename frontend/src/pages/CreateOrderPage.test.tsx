import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CreateOrderPage } from "./CreateOrderPage";
import { renderWithApp } from "../test/render";

describe("CreateOrderPage", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("shows client-side validation and does not send an invalid order", () => {
    renderWithApp(<CreateOrderPage />);
    fireEvent.change(screen.getByRole("textbox", { name: "Customer ID" }), {
      target: { value: "not-a-uuid" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create draft" }));

    expect(screen.getByText("Enter a valid customer UUID.")).toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
  });
});
