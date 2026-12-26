import assert from "node:assert/strict";
import test from "node:test";
import {generateKeyPairSync, sign, createHash} from "node:crypto";
import entry from "./entry.mjs";

test("control commits only the selected binding and changes the next request", async t => {
  const {privateKey,publicKey} = generateKeyPairSync("ed25519");
  const key = "a.example/customers/first";
  const env = {
    bindings:{[key]:"service","b.example/customer":"service"},
    origins:{service:"https://api.example"},
    operators:{[key]:{generation:"test",publicKey:Buffer.from(publicKey.export({format:"jwk"}).x,"base64url").toString("base64")}}
  };
  let current;
  env.STATE = {idFromName:name=>name, get:()=>({
    get:config=>current ??= {config,revision:"initial"},
    put:(rev,config)=>current.revision===rev ? current={config,revision:crypto.randomUUID()} : null
  })};
  const run = path=>entry.fetch(new Request("https://"+path),env);
  const control = async (method,revision,data) => {
    const url = "https://"+key+"/.well-known/publicedge/control";
    const body = JSON.stringify(data);
    const time = String(Math.floor(Date.now()/1000));
    const msg = ["publicedge-v1",method,url,time,revision,createHash("sha256").update(body??"").digest("hex")].join("\n");
    return entry.fetch(new Request(url,{method,body,headers:{
      "X-PublicEdge-Revision":revision,"X-PublicEdge-Timestamp":time,
      "X-PublicEdge-Signature":sign(null,Buffer.from(msg),privateKey).toString("base64")
    }}),env);
  };
  t.mock.method(globalThis,"fetch",async url=>Response.json({url}));
  const read = await (await control("GET","*")).json();
  assert.deepEqual(Object.keys(read.config.bindings),[key]);
  const update = {path:"/probe",target:"/healthz"};
  assert.equal((await control("POST",read.revision,update)).status,200);
  assert.equal((await run(key+"/probe")).status,404);
  const saved = await (await control("PUT",read.revision,update)).json();
  assert.equal((await control("PUT",read.revision,update)).status,409);
  const result = await run(key+"/probe");
  assert.equal(result.headers.get("X-PublicEdge-Revision"),saved.revision);
  assert.equal((await result.json()).url,"https://api.example/healthz");
  assert.equal((await run("b.example/customer/probe")).status,404);
  assert.equal((await control("DELETE",saved.revision,{path:"/probe"})).status,200);
  assert.equal((await run(key+"/probe")).status,404);
});
