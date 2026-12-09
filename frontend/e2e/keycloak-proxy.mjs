import http from "node:http";

const target = process.env.KEYCLOAK_PROXY_TARGET || "127.0.0.1:8081";
const [hostname, portValue] = target.split(":");
const port = Number(portValue || "8080");

http
  .createServer((request, response) => {
    const upstream = http.request(
      {
        hostname,
        port,
        path: request.url,
        method: request.method,
        headers: { ...request.headers, host: "localhost:8081" },
      },
      (upstreamResponse) => {
        response.writeHead(upstreamResponse.statusCode || 502, upstreamResponse.headers);
        upstreamResponse.pipe(response);
      },
    );
    upstream.on("error", () => {
      response.writeHead(502, { "Content-Type": "text/plain" });
      response.end("Local Keycloak is starting");
    });
    request.pipe(upstream);
  })
  .listen(8081, "0.0.0.0");
