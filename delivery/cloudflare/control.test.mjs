import test from "node:test";
import assert from "node:assert/strict";
import {generateKeyPairSync,createHash,sign} from "node:crypto";
import {control} from "./control.mjs";

const binding = "example.org/customer";
const url = "https://" + binding + "/.well-known/publicedge/control";
const pair = generateKeyPairSync("ed25519");
const baseline = {bindings:{[binding]:"a"},origins:{a:"https://a.example",b:"https://b.example"}};
const env = {
  OPERATOR_KEY: Buffer.from(pair.publicKey.export({format:"jwk"}).x,"base64url").toString("base64"),
  baseline, choices:{backup:{service:"b",mode:"redirect"}},
  explain: config => config.bindings[binding]
};

function signed(method, revision, input, options={}) {
  const body = input === undefined ? undefined : JSON.stringify(input);
  const timestamp = String(Math.floor(Date.now()/1000)+(options.offset ?? 0));
  const digest = createHash("sha256").update(body ?? "").digest("hex");
  const message = ["publicedge-v1",method,url,timestamp,revision,digest].join("\n");
  const signature = sign(null,Buffer.from(message),pair.privateKey).toString("base64");
  return new Request(options.url ?? url,{method:options.method ?? method,body:options.body ?? body,headers:{
    "X-PublicEdge-Timestamp":timestamp,"X-PublicEdge-Revision":String(revision),"X-PublicEdge-Signature":signature
  }});
}
function fixture() {
  let snapshot = {revision:1,config:structuredClone(baseline)};
  const store = {
    get:async()=>snapshot,
    put:async(revision,config)=>revision === snapshot.revision ? (snapshot={revision:revision+1,config}) : null
  };
  return (request,scope=env,validate=()=>true)=>control(request,scope,store,validate);
}

test("preview, commit, switch approved path and restore independently",async()=>{
  const run = fixture();
  const path = {path:"/probe",target:"/healthz"};
  const plan = await (await run(signed("POST",1,path))).json();
  assert.equal(plan.planned,true);
  assert.equal(plan.config.overrides[binding]["/probe"],"/healthz");
  assert.deepEqual((await (await run(signed("GET","*"))).json()).config,baseline);
  assert.equal((await run(signed("PUT",1,path))).status,200);
  const via = {via:"backup"};
  assert.equal((await run(signed("PUT",2,via))).status,200);
  assert.deepEqual((await (await run(signed("GET",3))).json()).explain,env.choices.backup);
  const restored = await (await run(signed("DELETE",3,via))).json();
  assert.deepEqual(restored.config,plan.config);
  assert.deepEqual((await (await run(signed("DELETE",4,{path:"/probe"}))).json()).config,baseline);
  assert.equal((await run(signed("PUT",1,path))).status,409);
});

test("reject unsigned, stale, tampered and cross-prefix commands",async()=>{
  const run = fixture();
  const via = {via:"backup"};
  assert.equal((await run(new Request(url))).status,401);
  for (const opts of [{offset:-120},{offset:120},{method:"DELETE"},{body:"{}"}]) {
    assert.equal((await run(signed("PUT",1,via,opts))).status,401);
  }
  for (const suffix of ["?scope=all","/"]) {
    assert.equal((await run(signed("GET","*",undefined,{url:url+suffix}))).status,404);
  }
  const other = url.replace("customer","other");
  assert.equal((await run(signed("PUT",1,via,{url:other}))).status,404);
  assert.equal((await run(signed("PUT",1,via,{url:other}),{...env,baseline:{bindings:{"example.org/other":"a"}}})).status,401);
  assert.equal((await run(signed("PUT","*",via))).status,409);
  for (const input of [{via:"constructor"},{via:"https://example.org"},{...via,origin:"x"},{path:"/probe",target:"/"},{path:"/healthz",target:"https://example.org"},{path:"/admin",target:"/"}]) {
    assert.equal((await run(signed("PUT",1,input))).status,400);
  }
  assert.equal((await run(signed("PUT",1,via),env,()=>{throw Error("invalid")})).status,400);
  const results = await Promise.all([run(signed("PUT",1,via)),run(signed("PUT",1,via))]);
  assert.deepEqual(results.map(r=>r.status).sort(),[200,409]);
});
