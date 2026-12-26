import test from "node:test"
import assert from "node:assert/strict"
import {library,nextTrack,gridAt,snapTime,buildSet,suggestions} from "./src/prep.js"

const items=["A","B","C","D"].map((id,i)=>({id,title:id,eligible:true,rating:i+2,bpm:120,energy:58+i,fingerprint:i%3}))
test("smart crates, filtered navigation and wrap",()=>{
  assert.deepEqual(library(items,{rule:"duplicates"},"","").map(r=>r.id),["A","D"])
  const list=library(items,{tracks:["A","C","D"]},"","energy")
  assert.equal(nextTrack(list,3),2)
  assert.equal(nextTrack(list,0),3)
  assert.equal(nextTrack(library(items,{rule:"favorites"},"C",""),2),-1)
})
test("variable grid uses the specified downbeats",()=>{
  const row={bpm:120,segments:[100,8100,16200]}
  assert.equal(gridAt(row,8200).beat,506.25)
  assert.equal(snapTime(row,16000),16200)
})
test("only consistent corrections lead to suggestions",()=>{
  const row={id:"X",duration:160,base:[{pad:4,ms:64000}],cues:[],sections:[],bpm:120}
  const history=items.map(r=>({...r,edited:[{pad:4,offset:-4}]}))
  assert.equal(suggestions(row,4,history)[0].ms,62000)
  assert.equal(suggestions(row,4,history.slice(0,2))[0].ms,64000)
})
test("set builder uses matches then includes unmatched tracks once",()=>{
  const pairs=[{out_index:1,in_index:3,bass:[],tempo_change:1,blend:{risk:"Low signal"}}]
  assert.deepEqual(buildSet(library(items,null,"",""),pairs,1).map(r=>r.i),[1,3,0,2])
})
