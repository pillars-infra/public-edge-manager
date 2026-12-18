// One operator key, baseline and atomic store per host/prefix. Store revisions
// must never recur, including when a delete restores an earlier configuration.
const paths = new Set(["/", "/healthz", "/openapi.json"]);
const encoder = new TextEncoder();
const reply = (status, value) => Response.json(value, {status, headers: {"Cache-Control": "no-store"}});
const fail = (status, error) => reply(status, {error});

function decode(value, size) {
  const raw = atob(value);
  if (raw.length !== size || btoa(raw) !== value) throw new Error("invalid base64");
  return Uint8Array.from(raw, c => c.charCodeAt(0));
}

async function verify(request, key, timestamp, revision, bytes) {
  if (!/^\d{10}$/.test(timestamp) || Math.abs(Date.now()/1000 - Number(timestamp)) > 60 ||
      !/^[\x21-\x7e]{1,256}$/.test(revision) || !revision) return false;
  try {
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    const hex = Array.from(digest, n => n.toString(16).padStart(2, "0")).join("");
    const message = ["publicedge-v1", request.method, new URL(request.url).href, timestamp, revision, hex].join("\n");
    const publicKey = await crypto.subtle.importKey("raw", decode(key,32), "Ed25519", false, ["verify"]);
    const signature = decode(request.headers.get("X-PublicEdge-Signature"),64);
    return await crypto.subtle.verify("Ed25519",publicKey,signature,encoder.encode(message));
  } catch {
    return false;
  }
}

function scoped(snapshot, binding) {
  const {config, revision} = snapshot;
  if (!["string","number"].includes(typeof revision) || !String(revision) || revision === "*" ||
      Object.keys(config.bindings).length !== 1 || !Object.hasOwn(config.bindings,binding) ||
      Object.keys(config.overrides ?? {}).some(k => k !== binding)) {
    throw new Error("invalid scope");
  }
  return {revision,config};
}

export async function control(request, env, store, validate) {
  const keys = Object.keys(env.baseline?.bindings ?? {});
  const binding = keys[0];
  if (keys.length !== 1 || !/^[a-z0-9.-]+(?:\/[A-Za-z0-9_-]+)+$/.test(binding) ||
      new URL(request.url).href !== "https://" + binding + "/.well-known/publicedge/control") {
    return fail(404,"unknown_binding");
  }
  const method = request.method;
  if (!["GET","POST","PUT","DELETE"].includes(method)) return fail(405,"unsupported_method");
  const timestamp = request.headers.get("X-PublicEdge-Timestamp");
  const revision = request.headers.get("X-PublicEdge-Revision");
  if (!env.OPERATOR_KEY || !timestamp || !revision) return fail(401,"unauthorized");
  const bytes = new Uint8Array(2048);
  let size = 0;
  if (request.body) {
    for await (const chunk of request.body) {
      if (chunk.length > bytes.length-size) return fail(413,"body_too_large");
      bytes.set(chunk,size);
      size += chunk.length;
    }
  }
  const body = bytes.subarray(0,size);
  if (!await verify(request,env.OPERATOR_KEY,timestamp,revision,body)) return fail(401,"unauthorized");
  try {
    const current = scoped(await store.get(),binding);
    if (revision !== String(current.revision) && !(method === "GET" && revision === "*")) {
      return fail(409,"revision_conflict");
    }
    if (method === "GET") {
      const explain = env.explain ? await env.explain(current.config) : undefined;
      return reply(200,{...current,explain});
    }
    const config = structuredClone(current.config);
    try {
      const input = JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(body));
      const remove = method === "DELETE";
      if (Object.hasOwn(input,"via")) {
        const {via} = input;
        if (Object.keys(input).length !== 1 || typeof via !== "string" ||
            !Object.hasOwn(env.choices ?? {},via)) return fail(400,"invalid_choice");
        const choice = env.choices[via];
        if (remove && JSON.stringify(config.bindings[binding]) !== JSON.stringify(choice)) {
          return fail(409,"choice_mismatch");
        }
        config.bindings[binding] = structuredClone(remove ? env.baseline.bindings[binding] : choice);
      } else {
        const probe = input.path === "/probe";
        if ((!paths.has(input.path) && !probe) || Object.keys(input).length !== (remove ? 1 : 2) ||
            (!remove && (!paths.has(input.target) || (probe && input.target === "/")))) {
          return fail(400,"invalid_override");
        }
        config.overrides ??= {};
        const routes = config.overrides[binding] ??= {};
        if (remove) {
          if (!Object.hasOwn(routes,input.path)) return fail(404,"override_missing");
          delete routes[input.path];
          if (!Object.keys(routes).length) delete config.overrides[binding];
          if (!Object.keys(config.overrides).length && !env.baseline.overrides) delete config.overrides;
        } else {
          routes[input.path] = input.target;
        }
      }
      await validate(config);
    } catch {
      return fail(400,"invalid_config");
    }
    if (method === "POST") return reply(200,{revision:current.revision,config,planned:true});
    const saved = await store.put(current.revision,config);
    return saved ? reply(200,scoped(saved,binding)) : fail(409,"revision_conflict");
  } catch {
    return fail(503,"store_unavailable");
  }
}
