import {test} from "node:test";
import assert from "node:assert/strict";
import {exampleGraph,key,scaled} from "../web/graph.mjs";
import {call} from "../web/api.mjs";

test("examples are independent and edge identities undirected",()=>{
  const [,edges]=exampleGraph("K5");
  assert.equal(edges.length,10);
  edges.pop();
  assert.equal(exampleGraph("K5")[1].length,10);
  assert.equal(key(["x","y"]),key(["y","x"]));
  assert.deepEqual(scaled({a:[0,0]}),{a:[220,185]});
});
test("JSON contract and Turkish error",async()=>{
  const body={mode:"quick",nodes:["İzmir"],edges:[]};
  await assert.rejects(call(body,async(url,options)=>{
    assert.equal(url,"/api/solve");
    assert.deepEqual(JSON.parse(options.body),body);
    return {ok:false,json:async()=>({error:"Meşgul"})};
  }),/Meşgul/);
});
