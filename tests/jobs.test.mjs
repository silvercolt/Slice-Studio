import test from 'node:test'
import assert from 'node:assert/strict'
import {combine} from '../dashboard/static/jobs91.js'

const original={id:'a',at:1,family:'a',staged:true}
const copy={...original,id:'b',at:4,restaged:true}
const past={at:2,source:'a',original:'A.gcode',status:'completed'}
test('printed slices cannot be reprinted without restaging',()=>{
 const [job]=combine([original],[past])
 assert.equal(job.label,'Printed')
 assert.equal(job.ready,false)
})
test('a fresh staged copy inherits history and permits review',()=>{
 const [job]=combine([original,copy],[past])
 assert.equal(job.label,'Restaged')
 assert.equal(job.ready,true)
 assert.equal(job.runs.length,1)
})
test('pending, uploaded, unstaged and previously used copies stay locked',()=>{
 for(const patch of [{pending:true},{upload:'B.gcode'},{staged:false}]){
  assert.equal(combine([{...copy,...patch}],[])[0].ready,false)
 }
 assert.equal(combine([copy],[{...past,source:'b'}])[0].ready,false)
})
test('printer-only records preserve status and cannot stage',()=>{
 const [j]=combine([],[{...past,source:null}])
 assert.equal(j.label,'Printed')
 assert.equal(j.ready,false)
})
