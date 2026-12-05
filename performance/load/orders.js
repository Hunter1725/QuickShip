import http from "k6/http";
import { Counter, Rate, Trend } from "k6/metrics";

const orderingBaseUrl = __ENV.ORDERING_BASE_URL || "http://ordering:8000/api/v1";
const productId = "00000000-0000-0000-0000-000000000001";
const customerId = "11111111-1111-4111-8111-111111111111";
const orderReadId = __ENV.LOADTEST_ORDER_ID;
const startEpochMs = Number(__ENV.PERF_START_EPOCH_MS || Date.now());

const workloadRequests = new Counter("workload_requests");
const workloadFailures = new Rate("workload_failures");
const workloadDuration = new Trend("workload_duration_ms", true);
const operationMetrics = {
  get_order: {
    requests: new Counter("requests_get_order"),
    failures: new Rate("failures_get_order"),
    duration: new Trend("duration_get_order_ms", true),
  },
  create_order: {
    requests: new Counter("requests_create_order"),
    failures: new Rate("failures_create_order"),
    duration: new Trend("duration_create_order_ms", true),
  },
  add_item: {
    requests: new Counter("requests_add_item"),
    failures: new Rate("failures_add_item"),
    duration: new Trend("duration_add_item_ms", true),
  },
  submit_order: {
    requests: new Counter("requests_submit_order"),
    failures: new Rate("failures_submit_order"),
    duration: new Trend("duration_submit_order_ms", true),
  },
};
const phaseMetrics = {
  warmup: { requests: new Counter("requests_warmup"), duration: new Trend("duration_warmup_ms", true) },
  steady: { requests: new Counter("requests_steady"), duration: new Trend("duration_steady_ms", true) },
  burst: { requests: new Counter("requests_burst"), duration: new Trend("duration_burst_ms", true) },
  recovery: { requests: new Counter("requests_recovery"), duration: new Trend("duration_recovery_ms", true) },
};

export const options = {
  systemTags: [
    "check",
    "error",
    "expected_response",
    "group",
    "method",
    "name",
    "scenario",
    "status",
  ],
  scenarios: {
    order_mix: {
      executor: "ramping-vus",
      startVUs: 5,
      stages: [
        { duration: "2m", target: 5 },
        { duration: "1s", target: 20 },
        { duration: "10m", target: 20 },
        { duration: "1s", target: 30 },
        { duration: "3m", target: 30 },
        { duration: "1s", target: 5 },
        { duration: "5m", target: 5 },
      ],
      gracefulRampDown: "5s",
    },
  },
  summaryTrendStats: ["avg", "min", "med", "max", "p(50)", "p(95)", "p(99)"],
};

const vuStates = new Map();

export function setup() {
  if (!orderReadId) {
    throw new Error("Set LOADTEST_ORDER_ID to an existing Order UUID before running the test.");
  }
  return { orderId: orderReadId };
}

function phaseAt(elapsedSeconds) {
  if (elapsedSeconds < 120) return "warmup";
  if (elapsedSeconds < 121) return "transition";
  if (elapsedSeconds < 721) return "steady";
  if (elapsedSeconds < 722) return "transition";
  if (elapsedSeconds < 902) return "burst";
  if (elapsedSeconds < 903) return "transition";
  if (elapsedSeconds < 1203) return "recovery";
  return "complete";
}

function getVuState(orderId) {
  if (!vuStates.has(__VU)) {
    vuStates.set(__VU, { orderId, orderIds: [orderId], drafts: [], readyToSubmit: [] });
  }
  return vuStates.get(__VU);
}

function record(operation, response, expectedStatus, phase, operationSucceeded) {
  const failed = !operationSucceeded || response.status !== expectedStatus;
  const duration = response.timings.duration;
  workloadRequests.add(1);
  workloadFailures.add(failed);
  workloadDuration.add(duration);

  const metrics = operationMetrics[operation];
  metrics.requests.add(1);
  metrics.failures.add(failed);
  metrics.duration.add(duration);

  if (phaseMetrics[phase]) {
    phaseMetrics[phase].requests.add(1);
    phaseMetrics[phase].duration.add(duration);
  }
}

function recordUnavailable(operation, phase) {
  workloadRequests.add(1);
  workloadFailures.add(true);
  workloadDuration.add(0);
  operationMetrics[operation].requests.add(1);
  operationMetrics[operation].failures.add(true);
  operationMetrics[operation].duration.add(0);
  if (phaseMetrics[phase]) {
    phaseMetrics[phase].requests.add(1);
    phaseMetrics[phase].duration.add(0);
  }
}

function sendJson(method, url, body, name) {
  return http[method](url, JSON.stringify(body), {
    headers: { "Content-Type": "application/json" },
    tags: { name, test: "quickship-order-mix" },
  });
}

function createOrder(state, phase) {
  const response = sendJson("post", `${orderingBaseUrl}/orders`, {
    customer_id: customerId,
    currency: "USD",
    shipping_address: {
      recipient_name: "QuickShip Load Test",
      line1: "100 Performance Avenue",
      city: "Da Nang",
      postal_code: "550000",
      country_code: "VN",
    },
  }, "POST /api/v1/orders");
  let orderId;
  if (response.status === 201) {
    try {
      orderId = JSON.parse(response.body).order_id;
    } catch {
      orderId = undefined;
    }
  }
  const succeeded = response.status === 201 && typeof orderId === "string";
  record("create_order", response, 201, phase, succeeded);
  if (succeeded) {
    state.drafts.push(orderId);
    state.orderIds.push(orderId);
  }
}

function addItem(state, phase) {
  const orderId = state.drafts.shift();
  if (!orderId) {
    recordUnavailable("add_item", phase);
    return;
  }
  const response = sendJson("post", `${orderingBaseUrl}/orders/${orderId}/items`, {
    product_id: productId,
    quantity: 1,
  }, "POST /api/v1/orders/{order_id}/items");
  const succeeded = response.status === 200;
  record("add_item", response, 200, phase, succeeded);
  if (succeeded) state.readyToSubmit.push(orderId);
}

function submitOrder(state, phase) {
  const orderId = state.readyToSubmit.shift();
  if (!orderId) {
    recordUnavailable("submit_order", phase);
    return;
  }
  const response = sendJson(
    "post",
    `${orderingBaseUrl}/orders/${orderId}/submit`,
    {},
    "POST /api/v1/orders/{order_id}/submit",
  );
  record("submit_order", response, 202, phase, response.status === 202);
}

export default function (setupData) {
  const phase = phaseAt((Date.now() - startEpochMs) / 1000);
  const state = getVuState(setupData.orderId);
  const slot = __ITER % 10;

  if (slot < 5) {
    const orderId = state.orderIds[__ITER % state.orderIds.length];
    const response = http.get(`${orderingBaseUrl}/orders/${orderId}`, {
      tags: {
        name: "GET /api/v1/orders/{order_id}",
        test: "quickship-order-mix",
      },
    });
    record("get_order", response, 200, phase, response.status === 200);
  } else if (slot < 7) {
    createOrder(state, phase);
  } else if (slot < 9) {
    addItem(state, phase);
  } else {
    submitOrder(state, phase);
  }
}
