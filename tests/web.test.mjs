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

import {ablationRequests, comparisonRequests, report} from "../web/experiments.mjs";

test("comparison freezes ten independent cold requests with a shared cap", () => {
  const graph = {nodes:["a"], edges:[], budget:10, seed:77, optimize:true, reuse:true};
  const requests = comparisonRequests(mode => ({...graph, mode,
    ...(mode === "custom_hybrid" ? {custom_hybrid:{reuse:true,seed:1}} : {})}));
  assert.equal(new Set(requests.map(x=>x.mode)).size, 10);
  assert.ok(requests.every(x=>x.budget_ms===250 && !("budget" in x) && !x.reuse && !x.optimize));
  const custom = requests.find(x=>x.mode==="custom_hybrid");
  assert.deepEqual(custom.custom_hybrid,{reuse:false,seed:77});
  graph.nodes.push("b");
  assert.deepEqual(custom.nodes,["a"]);
});

test("paired ablation ignores previous switches and never mutates the input", () => {
  const input={disabled:["batch"],reuse:true,edges:[["x","y"]]};
  const [[,base],[,off]]=ablationRequests(()=>input,"ldt");
  assert.deepEqual(base.disabled,[]);
  assert.deepEqual(off,{...base, disabled:["ldt"]});
  off.edges[0].pop();
  assert.deepEqual(base.edges,input.edges);
  assert.equal(input.reuse,true);
});

test("quick report labels uncertified steps", () => {
  const result={nodes:["a","b"],edges:[["a","b"]],mode:"quick",steps:[{sertifika:[],kaldirilan:["a","b"]}],removed:[["a","b"]],final_edges:[]};
  assert.match(report(result,{}), /a–b \(sertifikasız\)/);
});
