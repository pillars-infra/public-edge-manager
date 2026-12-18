// A proxy receives a registered route ID, never a client-selected destination.
const reads = new Set(["/", "/healthz", "/openapi.json"]);
const id = /^[A-Za-z0-9_-]{1,96}$/;
const own = (object, key) => Object.hasOwn(object, key) ? object[key] : undefined;

function requireValid(condition, message) {
  if (!condition) throw new TypeError(message);
}

function record(value) {
  requireValid(value && typeof value === "object" && !Array.isArray(value), "expected object");
  return value;
}

function identifier(value) {
  requireValid(typeof value === "string" && id.test(value), "invalid identifier");
  return value;
}

function origin(value, hosts) {
  requireValid(typeof value === "string", "unknown egress");
  const url = new URL(value);
  requireValid(url.protocol === "https:" && url.origin === value && !url.hostname.endsWith("."),
    "canonical HTTPS origin required");
  requireValid(!hosts.has(url.hostname), "origin loops into ingress");
  return value;
}

function binding(config, key, hosts) {
  const host = key.split("/")[0];
  const raw = config.bindings[key];
  const spec = typeof raw === "string"
    ? {service: raw, provider:"default", ingress:"default", egress:"default", tlsIdentity:host}
    : record(raw);
  const {service, provider, ingress, egress, tlsIdentity, mode="proxy", hops=[], routeId} = spec;
  [service, provider, ingress, egress].forEach(identifier);
  requireValid(tlsIdentity === host, "TLS identity does not match ingress");
  requireValid(mode === "proxy" || mode === "redirect", "invalid forwarding mode");
  requireValid(Array.isArray(hops) && hops.length <= 4 && (!hops.length || mode === "proxy"),
    "invalid proxy path");
  const candidates = own(record(config.origins), service);
  const selected = typeof candidates === "string"
    ? (egress === "default" ? candidates : null)
    : own(record(candidates), egress);
  const destination = origin(selected, hosts);
  let endpoint = destination;
  if (hops.length) {
    identifier(routeId);
    const visited = new Set([new URL(destination).hostname]);
    let next = destination;
    for (let i = hops.length - 1; i >= 0; i--) {
      const proxy = record(own(record(config.trustedProxies), identifier(hops[i])));
      const address = origin(proxy.origin, hosts);
      const name = new URL(address).hostname;
      requireValid(!visited.has(name), "proxy cycle");
      visited.add(name);
      requireValid(own(record(proxy.routes), routeId) === next, "unregistered proxy path");
      next = hops[i];
      endpoint = address + "/v1/forward/" + routeId;
    }
  } else {
    requireValid(routeId === undefined, "route ID requires an ordered proxy path");
  }
  return {key, service, provider, ingress, egress, tlsIdentity, mode, hops:[...hops],
          routeId, origin:destination, endpoint};
}

function compile(config) {
  const keys = Object.keys(record(config.bindings));
  const hosts = new Set();
  const occupied = new Set(keys);
  for (const key of keys) {
    const [host,...parts] = key.split("/");
    requireValid(host.length <= 253 && host.split(".").every(label =>
      /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label)) &&
      new URL("https://" + host).hostname === host && parts.length > 0, "invalid host or prefix");
    let parent = host;
    for (const segment of parts) {
      identifier(segment);
      requireValid(!occupied.has(parent), "conflicting route prefixes");
      parent += "/" + segment;
    }
    hosts.add(host);
  }
  const routes = new Map(keys.map(key => [key, binding(config, key, hosts)]));
  for (const [key, mapping] of Object.entries(record(config.overrides ?? {}))) {
    requireValid(routes.has(key), "override without binding");
    for (const [path, target] of Object.entries(record(mapping))) {
      requireValid((reads.has(path) || path === "/probe") && reads.has(target) &&
        !(path === "/probe" && target === "/"), "unsupported path override");
    }
  }
  return routes;
}

export function validate(config) {
  compile(config);
  return true;
}

export function resolve(config, host, pathname, ingressId) {
  for (const [key, route] of compile(config)) {
    const prefix = key.slice(host.length);
    if (!key.startsWith(host + "/") ||
        !(pathname === prefix || pathname.startsWith(prefix + "/"))) continue;
    if (ingressId !== undefined && ingressId !== route.ingress) return null;
    const requested = pathname.slice(prefix.length) || "/";
    const overrides = own(config.overrides ?? {}, key) ?? {};
    const path = own(overrides, requested) ?? requested;
    if (!reads.has(path)) return null;
    const {endpoint, ...result} = route;
    return {...result, path, target:endpoint + path};
  }
  return null;
}
