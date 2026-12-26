import test from "node:test";
import assert from "node:assert/strict";
import {resolve, validate} from "./routing.mjs";

function fixture() {
  return {
    origins:{svc:{east:"https://east.test",west:"https://west.test"}},
    bindings:{
      "one.test/a":{service:"svc",provider:"alpha",ingress:"edge1",egress:"east",tlsIdentity:"one.test"},
      "two.test/b/v1":{service:"svc",provider:"beta",ingress:"edge2",egress:"west",tlsIdentity:"two.test",
        hops:["first","second"],routeId:"approved"}
    },
    trustedProxies:{
      first:{origin:"https://p1.test",routes:{approved:"second"}},
      second:{origin:"https://p2.test",routes:{approved:"https://west.test"}}
    }
  };
}

test("shared service with independent entries, exits and revocation", () => {
  const config = fixture();
  const direct = resolve(config,"one.test","/a/healthz","edge1");
  assert.equal(direct.target,"https://east.test/healthz");
  assert.equal(resolve(config,"one.test","/a","edge2"),null);
  const via = resolve(config,"two.test","/b/v1/openapi.json");
  assert.equal(via.service,direct.service);
  assert.equal(via.origin,"https://west.test");
  assert.equal(via.target,"https://p1.test/v1/forward/approved/openapi.json");
  assert.equal(via.provider,"beta");
  delete config.bindings["two.test/b/v1"];
  assert.equal(resolve(config,"two.test","/b/v1"),null);
  assert.deepEqual(resolve(config,"one.test","/a/healthz"),direct);
});

test("legacy discovery and scoped ephemeral probe", () => {
  const config = {bindings:{"one.test/a":"svc"}, origins:{svc:"https://api.test"}};
  assert.equal(resolve(config,"one.test","/a").target,"https://api.test/");
  for (const path of ["/ab","/a%2fhealthz","/a/admin","/a/probe","/a//"]) {
    assert.equal(resolve(config,"one.test",path),null);
  }
  config.overrides = {"one.test/a":{"/probe":"/healthz"}};
  assert.equal(resolve(config,"one.test","/a/probe").target,"https://api.test/healthz");
  config.overrides["one.test/a"]["/probe"] = "/openapi.json";
  assert.equal(resolve(config,"one.test","/a/probe").target,"https://api.test/openapi.json");
  delete config.overrides["one.test/a"]["/probe"];
  assert.equal(resolve(config,"one.test","/a/probe"),null);
});

test("redirect requires direct egress", () => {
  const config = fixture();
  config.bindings["one.test/a"].mode = "redirect";
  assert.equal(resolve(config,"one.test","/a").mode,"redirect");
  config.bindings["two.test/b/v1"].mode = "redirect";
  assert.throws(()=>validate(config));
});

test("reject conflicts, cycles, unregistered hops and arbitrary destinations", () => {
  for (const change of [
    c=>c.bindings["one.test/a/sub"]=c.bindings["one.test/a"],
    c=>c.bindings["one.test/a"].tlsIdentity="other.test",
    c=>c.origins.svc.west="https://one.test",
    c=>c.origins.svc.east="https://bad.test/path",
    c=>c.trustedProxies.first.origin="https://p2.test",
    c=>c.trustedProxies.second.origin="https://west.test",
    c=>c.trustedProxies.first.routes.approved="first",
    c=>delete c.trustedProxies.second.routes.approved,
    c=>c.bindings["two.test/b/v1"].hops.reverse(),
    c=>c.bindings["two.test/b/v1"].hops=Array(5).fill("first"),
    c=>c.overrides={"one.test/a":{"/probe":"https://other.test"}},
    c=>c.overrides={"one.test/a":{"/admin":"/healthz"}},
  ]) {
    const config = fixture();
    change(config);
    assert.throws(()=>validate(config));
  }
});
