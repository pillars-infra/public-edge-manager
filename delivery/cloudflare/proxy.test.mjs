import test from "node:test";
import assert from "node:assert/strict";
import https from "node:https";
import {mkdtempSync, readFileSync, rmSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {forward} from "./proxy.mjs";
import {resolve} from "./routing.mjs";

test("real HTTPS entry to two registered proxy hops to egress", async t => {
  const cwd = mkdtempSync(join(tmpdir(),"proxy-tls-"));
  t.after(()=>rmSync(cwd,{recursive:true,force:true}));
  execFileSync("openssl",["req","-x509","-newkey","rsa:2048","-nodes","-days","1",
    "-subj","/CN=one.test","-addext","subjectAltName=DNS:one.test,DNS:two.test,DNS:origin.test",
    "-keyout","key","-out","cert"],{cwd,stdio:"ignore"});
  const tls={cert:readFileSync(join(cwd,"cert")),key:readFileSync(join(cwd,"key"))};
  const receipts=[];
  const config={origins:{},trustedProxies:{},bindings:{
    "brand.test/api":{service:"svc",ingress:"ingress",egress:"default",provider:"dns",
      tlsIdentity:"brand.test",hops:["one","two"],routeId:"approved"}
  }};
  function send(url, options={}) {
    const target = new URL(url);
    return new Promise((accept,reject)=>{
      const request=https.request(target,{...options,ca:tls.cert,agent:false,
        hostname:"127.0.0.1",servername:target.hostname,
        headers:{...options.headers,Host:target.host}},res=>{
        const chunks=[];
        res.on("data",chunk=>chunks.push(chunk));
        res.on("end",()=>accept(new Response(options.method==="HEAD"?null:Buffer.concat(chunks),
          {status:res.statusCode,headers:res.headers})));
      });
      request.on("error",reject);
      request.end();
    });
  }
  async function listen(name) {
    const server=https.createServer(tls,async(req,res)=>{
      receipts.push([name,req.url,req.headers.authorization,req.headers["x-publicedge-step"]]);
      if (name==="origin") {
        res.writeHead(200,{"Content-Type":"application/json","Set-Cookie":"private"});
        res.end('{"live":true}');
        return;
      }
      const response=await forward(new Request("https://"+req.headers.host+req.url,
        {method:req.method,headers:req.headers}),config,name,send);
      res.writeHead(response.status,Object.fromEntries(response.headers));
      res.end(Buffer.from(await response.arrayBuffer()));
    });
    await new Promise(ready=>server.listen(0,"127.0.0.1",ready));
    t.after(()=>server.close());
    return "https://"+name+".test:"+server.address().port;
  }
  const origin=await listen("origin"), one=await listen("one"), two=await listen("two");
  config.origins.svc=origin;
  config.trustedProxies={one:{origin:one,routes:{approved:"two"}},two:{origin:two,routes:{approved:origin}}};
  const {target}=resolve(config,"brand.test","/api/healthz");
  const response=await send(target,{headers:{Authorization:"private"}});
  assert.deepEqual(await response.json(),{live:true});
  assert.equal(response.headers.get("set-cookie"),null);
  assert.deepEqual(receipts,[
    ["one","/v1/forward/approved/healthz","private",undefined],
    ["two","/v1/forward/approved/healthz",undefined,"1"],
    ["origin","/healthz",undefined,undefined]
  ]);
  assert.equal((await send(target,{method:"HEAD"})).status,200);
  assert.equal((await send(target.replace(one,two))).status,403);
  assert.equal((await send(target,{method:"POST"})).status,405);
  assert.equal((await send(target+"?target=other")).status,404);
  assert.equal((await send(target.replace("approved","other"))).status,404);
  config.trustedProxies.two.routes.approved="one";
  assert.equal((await send(target)).status,502);
  delete config.bindings["brand.test/api"];
  assert.equal((await send(target)).status,404);
  assert.equal(receipts.filter(([name])=>name==="origin").length,2);
});

test("private bindings check the next hop and discard forged origin receipts",async()=>{
  const config={
    origins:{svc:"https://origin.test"},
    bindings:{"brand.test/api":{service:"svc",provider:"dns",ingress:"front",egress:"default",
      tlsIdentity:"brand.test",routeId:"approved",hops:["one","two"]}},
    trustedProxies:{
      one:{origin:"https://one.test",routes:{approved:"two"}},
      two:{origin:"https://two.test",routes:{approved:"https://origin.test"}}
    }
  };
  const req=new Request(resolve(config,"brand.test","/api/openapi.json").target);
  const origin=async url=>{
    assert.equal(url,"https://origin.test/openapi.json");
    return Response.json({ok:true},{headers:{"X-PublicEdge-Hops":"forged"}});
  };
  config.HOP_two={fetch:(url,options)=>forward(new Request(url,options),config,"two",origin)};
  const response=await forward(req,config,"one");
  assert.equal(response.headers.get("X-PublicEdge-Hops"),"one,two");
  assert.deepEqual(await response.json(),{ok:true});
  config.HOP_two={fetch:async()=>Response.json({ok:true})};
  assert.equal((await forward(req,config,"one")).status,502);
});
