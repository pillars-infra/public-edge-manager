import test from "node:test";
import assert from "node:assert/strict";
import entry from "./entry.mjs";
const env = {bindings: {"a.example/customer":"svc","b.example/other":"svc"},origins:{svc:"https://api.example"}};
const run = (path, method="GET") => entry.fetch(new Request("https://" + path, {method,headers:{Cookie:"private",Authorization:"private"}}), env);

test("independent prefixes share one service without credentials", async t => {
  const mock = t.mock.method(globalThis,"fetch", async () => Response.json({ok:true},{headers:{"Set-Cookie":"private"}}));
  for (const [path, target] of [["a.example/customer","/"],["b.example/other/","/"],["a.example/customer/healthz","/healthz"],["b.example/other/openapi.json","/openapi.json"]]) {
    const response = await run(path);
    assert.equal(response.status,200);
    assert.equal(response.headers.get("Set-Cookie"),null);
    const [url,opts] = mock.mock.calls.at(-1).arguments;
    assert.equal(url,env.origins.svc+target);
    assert.deepEqual(opts.headers,{Accept:"application/json","Accept-Encoding":"identity"});
  }
});
test("reject unknown bindings, management and writes before fetch",async t=>{
  const mock=t.mock.method(globalThis,"fetch",async()=>Response.json({}));
  for(const path of ["a.example/other","b.example/customer","a.example/customer/admin","a.example/customer?x=y","c.example/customer","a.example/customer%2Fhealthz"])
    assert.equal((await run(path)).status,404);
  assert.equal((await run("a.example/customer","POST")).status,405);
  assert.equal(mock.mock.callCount(),0);
});
test("reject redirects and cycles",async t=>{
  const mock=t.mock.method(globalThis,"fetch",async()=>Response.redirect("https://a.example/customer"));
  assert.equal((await run("a.example/customer")).status,502);
  assert.equal((await entry.fetch(new Request("https://a.example/customer"),{...env,origins:{svc:"https://b.example"}})).status,502);
  assert.equal(mock.mock.callCount(),1);
});
