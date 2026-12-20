const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const fs = require('node:fs/promises');
const server=spawn(process.env.PYTHON||'python',['sunucu.py','--no-browser'],{stdio:'inherit'});
(async()=>{
  let browser;
  try {
    for(let i=0;i<80;i++){
      try {
        const response = await fetch('http://127.0.0.1:8765/');
        const html = await response.text();
        if (response.ok && html.includes('PlanarGraf')) break;
      } catch {}
      if(i===79)throw Error('Server not ready');
      await new Promise(r=>setTimeout(r,250));
    }
    browser=await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_PATH});
    const page=await browser.newPage({acceptDownloads:true});
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.goto('http://127.0.0.1:8765/');
    assert.equal(await page.locator('#mode').inputValue(),'quick');
    const quickResponse=page.waitForResponse(r=>r.url().endsWith('/api/solve'));
    await page.locator('#run').click();
    const quick=await (await quickResponse).json();
    assert.equal(quick.mode,'quick');
    assert.equal(quick.geometry_verified,true);
    assert.equal(quick.research.oracle,'rustworkx');
    await page.waitForFunction(()=>!document.querySelector('#labSolve').disabled);
    await page.locator('[data-page=research]').click();
    await page.locator('#budget').evaluate(e=>e.value='2');
    await page.locator('#iterations').evaluate(e=>e.value='20');
    await page.locator('#labSolve').click();
    await page.waitForFunction(()=>document.querySelector('#labMetrics').children.length===4);
    await page.waitForFunction(()=>!document.querySelector('#labSolve').disabled);
    assert.match(await page.locator('#labMetrics').innerText(),/9/);
    assert.match(await page.locator('#labCertInfo').innerText(),/K5/);
    assert.ok(await page.locator('#labGraph line.edge').count()>=10);
    assert.ok(await page.locator('#labChart polyline').count()===2);
    const requests=[];
    page.on('request',req=>{if(req.url().endsWith('/api/solve')&&req.method()==='POST')requests.push(req.postDataJSON())});
    await page.locator('#labAblationRun').click();
    await page.waitForFunction(()=>document.querySelector('#labExperimentStatus').textContent.startsWith('Tamamlandı'),{},{timeout:30000});
    assert.equal(await page.locator('#labExperiment tr').count(),2);
    assert.equal(requests.length,2);
    assert.deepEqual(requests[0].nodes,requests[1].nodes);
    assert.deepEqual(requests[0].edges,requests[1].edges);
    assert.equal(requests[0].budget,requests[1].budget);
    assert.equal(requests[0].seed,requests[1].seed);
    assert.equal(requests[0].reuse,false);assert.equal(requests[1].reuse,false);
    assert.deepEqual(requests[0].disabled,[]);
    assert.deepEqual(requests[1].disabled,['hitting_set']);
    const downloadPromise=page.waitForEvent('download');await page.locator('#labExport').click();
    const download=await downloadPromise;const artifact=JSON.parse(await fs.readFile(await download.path(),'utf8'));
    assert.equal(artifact.schema,'planargraf-r11');
    assert.equal(artifact.ablation.runs.length,2);
    assert.equal(artifact.analysis.result.geometry_verified,true);
    await page.locator('[data-page=editor]').click();await page.locator('#example').selectOption('K6');
    await page.locator('[data-page=research]').click();
    assert.equal(await page.locator('#labMetrics .metric').count(),0);
    assert.equal(await page.locator('#labExperiment tr').count(),0);
    assert.equal(await page.locator('#labExport').isDisabled(),true);
    await page.locator('[data-page=compare]').click();
    await page.locator('#compareRun').click();
    await page.waitForFunction(()=>!document.querySelector('#compareRun').disabled);
    assert.equal(await page.locator('#comparison tr').count(),10);
    assert.equal(await page.locator('#comparison td').count(),60);
    const comparison=requests.slice(2);
    assert.equal(comparison.length,10);
    assert.ok(comparison.every(x=>x.budget_ms===250 && !x.reuse && !x.optimize && !("budget" in x)));
    assert.deepEqual(errors,[]);
    console.log('Research laboratory browser acceptance PASS');
  } finally {if(browser)await browser.close();server.kill();}
})().catch(e=>{console.error(e);process.exitCode=1});
