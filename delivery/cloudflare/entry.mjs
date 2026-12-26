import {resolve, validate} from "./routing.mjs";
import {control} from "./control.mjs";

const controlPath = "/.well-known/publicedge/control";

function scope(env, key) {
  const binding = env.bindings[key];
  const choices = env.choices?.[key] ?? {};
  const routes = [binding, ...Object.values(choices)];
  const origins = {}, trustedProxies = {};
  for (const route of routes) {
    const id = typeof route === "string" ? route : route.service;
    origins[id] = env.origins[id];
    for (const hop of route.hops ?? []) {
      const {origin, routes:table} = env.trustedProxies[hop];
      const proxy = trustedProxies[hop] ??= {origin,routes:{}};
      proxy.routes[route.routeId] = table[route.routeId];
    }
  }
  const baseline = {bindings:{[key]:binding}, origins};
  if (Object.keys(trustedProxies).length) baseline.trustedProxies = trustedProxies;
  return {baseline,choices};
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const full = url.hostname + url.pathname;
    const key = Object.keys(env.bindings).find(k => full === k || full.startsWith(k + "/"));
    if (!key || url.search || url.port || url.protocol !== "https:") {
      return new Response(null,{status:404});
    }
    try {
      const {baseline,choices} = scope(env,key);
      const operator = env.operators?.[key];
      const check = config => {
        validate(config);
        // Check cycles against the whole deployment without disclosing sibling routes.
        validate({...config, origins:env.origins, bindings:{...env.bindings,...config.bindings},
          ...(env.trustedProxies && {trustedProxies:env.trustedProxies})});
      };
      const lookup = (config,path) => resolve(config,url.hostname,path,env.ingress);
      let store;
      if (operator) {
        const id = env.STATE.idFromName(JSON.stringify([key,operator.generation]));
        const stub = env.STATE.get(id);
        store = {get:()=>stub.get(baseline),put:(rev,cfg)=>stub.put(rev,cfg)};
      }
      if (full === key + controlPath) {
        if (!operator) return new Response(null,{status:404});
        return control(request,{baseline,choices,OPERATOR_KEY:operator.publicKey,
          explain:config=>({choices:Object.keys(choices),routes:["/","/healthz","/openapi.json","/probe"].map(
            path=>lookup(config,key.slice(url.hostname.length)+path)).filter(Boolean)})},store,check);
      }
      const {config,revision} = store ? await store.get() : {config:baseline,revision:"static"};
      check(config);
      const route = lookup(config,url.pathname);
      if (!route) return new Response(null,{status:404});
      if (!["GET","HEAD"].includes(request.method)) {
        return new Response(null,{status:405,headers:{Allow:"GET, HEAD"}});
      }
      const headers = {"Cache-Control":"no-store","X-PublicEdge-Revision":revision};
      if (route.mode === "redirect") {
        return new Response(null,{status:307,headers:{...headers,Location:route.target}});
      }
      const first = route.hops.length && env["HOP_" + route.hops[0]];
      const upstream = await (first ? first.fetch.bind(first) : fetch)(route.target, {
        method:request.method, redirect:"manual", headers:{Accept:"application/json","Accept-Encoding":"identity"},
        signal:AbortSignal.timeout(8000)
      });
      if (upstream.status !== 200 || !/^application\/json(?:;|$)/i.test(upstream.headers.get("content-type") || "")) {
        return new Response(null,{status:upstream.status >= 500 ? upstream.status : 502});
      }
      if (first) {
        const receipt = upstream.headers.get("X-PublicEdge-Hops");
        if (receipt !== route.hops.join(",")) return new Response(null,{status:502});
        headers["X-PublicEdge-Hops"] = receipt;
      }
      return new Response(request.method === "HEAD" ? null : await upstream.arrayBuffer(),{headers:{...headers,"Content-Type":"application/json",
        "X-Content-Type-Options":"nosniff"}});
    } catch {
      return new Response(null,{status:502});
    }
  }
};
