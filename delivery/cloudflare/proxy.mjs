import {validate} from "./routing.mjs";

const pattern = /^\/v1\/forward\/([A-Za-z0-9_-]{1,96})(\/(?:healthz|openapi\.json)?)$/;
const stepHeader = "X-PublicEdge-Step";
const reject = status => new Response(null, {status});

// Bind one handler to one proxy identity. A registration alone is insufficient
// after revocation: a matching active binding must still authorize this hop.
export async function forward(request, config, proxyId, transport = fetch) {
  const url = new URL(request.url);
  const match = pattern.exec(url.pathname);
  if (!match || url.search || url.protocol !== "https:") return reject(404);
  if (!["GET", "HEAD"].includes(request.method)) {
    return new Response(null, {status:405, headers:{Allow:"GET, HEAD"}});
  }
  const [, routeId, path] = match;
  const proxies = config.trustedProxies;
  if (!proxies || !Object.hasOwn(proxies, proxyId) || proxies[proxyId]?.origin !== url.origin) {
    return reject(404);
  }
  try {
    validate(config);
    const bindings = Object.values(config.bindings).filter(b => b.routeId === routeId && b.hops.includes(proxyId));
    if (!bindings.length) return reject(404);
    const step = bindings[0].hops.indexOf(proxyId);
    if (bindings.some(b => b.hops.indexOf(proxyId) !== step)) return reject(409);
    if ((request.headers.get(stepHeader) ?? "0") !== String(step)) return reject(403);

    const next = proxies[proxyId].routes[routeId];
    const headers = {Accept:"application/json","Accept-Encoding":"identity"};
    const last = step === bindings[0].hops.length - 1;
    if (!last) headers[stepHeader] = String(step+1);
    const target = last ? next + path : proxies[next].origin + url.pathname;
    const channel = !last && config["HOP_" + next];
    const response = await (channel ? channel.fetch.bind(channel) : transport)(target, {
      method:request.method, headers, redirect:"manual", signal:AbortSignal.timeout(8000)
    });
    if (response.status !== 200 || !/^application\/json(?:;|$)/i.test(response.headers.get("content-type") || "")) {
      await response.body?.cancel();
      return reject(502);
    }
    // Only trust a downstream receipt from the configured private service.
    const chain = channel ? response.headers.get("X-PublicEdge-Hops") : "";
    if (channel && chain !== bindings[0].hops.slice(step+1).join(",")) return reject(502);
    return new Response(request.method === "HEAD" ? null : await response.arrayBuffer(), {
      headers:{"X-PublicEdge-Hops":chain ? proxyId+","+chain : proxyId,"Content-Type":"application/json","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
    });
  } catch {
    return reject(502);
  }
}

export default {fetch:(request, env) => forward(request, env, env.proxyId)};
