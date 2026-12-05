import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiError } from "../api/client";
import { ApiProblemAlert } from "./ApiProblemAlert";

describe("ApiProblemAlert", () => {
  it("renders the Problem Details text and correlation ID", () => {
    render(
      <ApiProblemAlert
        error={
          new ApiError(409, {
            type: "about:blank",
            title: "Conflict",
            status: 409,
            detail: "This order cannot be submitted in its current state.",
            instance: "/api/v1/orders/test/submit",
            correlation_id: "support-trace-42",
          })
        }
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "This order cannot be submitted in its current state.",
    );
    expect(screen.getByText("support-trace-42")).toBeInTheDocument();
  });
});
