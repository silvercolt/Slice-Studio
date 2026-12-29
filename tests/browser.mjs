// Run from the repository root after initialize.py. All network requests are intercepted.
import {chromium} from 'playwright-core'
import {createRequire} from 'node:module'
import {execFileSync} from 'node:child_process'
import {readFileSync,writeFileSync,readdirSync,mkdirSync,mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join,relative,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import assert from 'node:assert/strict'
import {fixture} from './printer.mjs'
import {checks} from './scenarios.mjs'

const require=createRequire(import.meta.url)
const convert=require('v8-to-istanbul')
const map=require('istanbul-lib-coverage').createCoverageMap({})
const scriptFiles=readdirSync('dashboard/static').filter(name=>name.endsWith('.js')&&!['OrbitControls.js','STLLoader.js','three.js'].includes(name))
const sources=new Map([...scriptFiles.map(name=>[name,'dashboard/static/'+name]),['sw.js','dashboard/v61/sw.js']])

async function merge(entry) {
  if(!entry.url.startsWith('file:')&&!entry.url.startsWith('https://studio.test/static/')) return
  const url=new URL(entry.url)
  const name=url.pathname.split('/').pop()
  const file=sources.get(name)
  if(!file || (url.protocol==='file:' && fileURLToPath(url)!==resolve(file))) return
  const source=readFileSync(file,'utf8')
  if(entry.source!==undefined) assert.equal(entry.source,source)
  const coverage=convert(resolve(file),0,{source})
  await coverage.load()
  coverage.applyCoverage(entry.functions)
  map.merge(coverage.toIstanbul())
}
const temp=mkdtempSync(join(tmpdir(),'slice-v8-'))
try{
  mkdirSync('reports',{recursive:true})
  const args=['--test','--test-reporter=spec','--test-reporter-destination=stdout',
              '--test-reporter=junit','--test-reporter-destination=reports/node.xml']
  execFileSync(process.execPath,args,{env:{...process.env,NODE_V8_COVERAGE:temp},stdio:'inherit'})
  for(const item of readdirSync(temp)) {
    for(const entry of JSON.parse(readFileSync(join(temp,item))).result)await merge(entry)
  }
}finally{rmSync(temp,{recursive:true,force:true})}

const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']})
const failures=[]
try{
 for(const check of checks){
  const page=await browser.newPage({viewport:{width:1360,height:880},serviceWorkers:'block'})
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.setDefaultTimeout(5000)
  await page.coverage.startJSCoverage({resetOnNavigation:false})
  try{
    const f=await fixture(page)
    await check(f)
    assert.deepEqual(errors,[])
    assert.deepEqual(f.unexpected,[])
    console.log('PASS',check.name)
  }catch(err){
    console.error('FAIL',check.name,errors,err)
    failures.push(check.name)
  }finally{
    for(const entry of await page.coverage.stopJSCoverage())await merge(entry)
    await page.close()
  }
 }
}finally{await browser.close()}

const lcov=[]
for(const file of map.files()){
 const path=relative(process.cwd(),file).replaceAll('\\','/')
 const result=map.fileCoverageFor(file)
 const lines=Object.entries(result.getLineCoverage())
 const missing=lines.filter(([,hits])=>!hits).map(([line])=>Number(line))
 const gaps=[]
 for(const line of missing){
   if(gaps.at(-1)?.end===line-1)gaps.at(-1).end=line
   else gaps.push({start:line,end:line})
 }
 console.log(path,result.toSummary().lines.pct+'%',gaps.map(({start,end})=>start===end?start:start+'-'+end).join(','))
 lcov.push('TN:','SF:'+path)
 for(const [line,count] of lines)lcov.push('DA:'+line+','+count)
 for(const [id,counts] of Object.entries(result.b)){
   const line=result.branchMap[id].loc.start.line
   counts.forEach((count,n)=>lcov.push(['BRDA:'+line,id,n,count].join(',')))
 }
 const summary=result.toSummary()
 lcov.push('LF:'+summary.lines.total,'LH:'+summary.lines.covered,'BRF:'+summary.branches.total,'BRH:'+summary.branches.covered,'end_of_record')
}
mkdirSync('reports',{recursive:true})
writeFileSync('reports/lcov.info',lcov.join('\n')+'\n')
console.log('Total browser/Node lines and branches',map.getCoverageSummary().lines,map.getCoverageSummary().branches)
assert.deepEqual(failures,[])
for(const file of sources.values())assert.ok(map.files().includes(resolve(file)),'Missing coverage for '+file)
