// Discovery links retain their canonical authority, including signed endpoints.
const paths = new Map([["", "/"], ["/", "/"], ["/healthz", "/healthz"], ["/openapi.json", "/openapi.json"]]);

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const [prefix, ...tail] = url.pathname.slice(1).split("/");
    const service = env.bindings[url.hostname + "/" + prefix];
    const origin = Object.hasOwn(env.origins, service) && env.origins[service];
    const path = paths.get(tail.length ? "/" + tail.join("/") : "");
    if (!origin || !path || url.search || url.protocol !== "https:") {
      return new Response(null, {status: 404});
    }
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response(null, {status: 405, headers: {Allow: "GET, HEAD"}});
    }
    const target = new URL(origin);
    if (target.protocol !== "https:" || target.origin !== origin ||
        Object.keys(env.bindings).some(key => key.startsWith(target.hostname + "/"))) {
      return new Response(null, {status: 502});
    }
    try {
      const upstream = await fetch(origin + path, {
        method: request.method, redirect: "manual", headers: {Accept: "application/json"},
        signal: AbortSignal.timeout(8000)
      });
      if (upstream.status !== 200 || !/^application\/json(?:;|$)/i.test(upstream.headers.get("content-type") || "")) {
        return new Response(null, {status: upstream.status >= 500 ? upstream.status : 502});
      }
      return new Response(upstream.body, {headers: {"Content-Type": "application/json",
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}});
    } catch {
      return new Response(null, {status: 502});
    }
  }
};
