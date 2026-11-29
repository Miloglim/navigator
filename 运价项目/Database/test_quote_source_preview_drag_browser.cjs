const assert = require('node:assert/strict');
const {chromium} = require('playwright');

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport:{width:1280,height:800}});
    await page.goto('http://127.0.0.1:8795/', {waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => typeof quoteEditorEnsureSourcePreview === 'function');
    await page.evaluate(() => {
      document.getElementById('auth-modal')?.setAttribute('hidden','');
      const preview=quoteEditorEnsureSourcePreview();
      preview.innerHTML='<div class="quote-source-preview-head"><b>群聊运价</b><span>测试群</span><button type="button" class="quote-source-preview-close" onclick="quoteEditorHideSourcePreview()">×</button></div><div style="height:120px">内容</div>';
      preview.hidden=false;preview.dataset.pinned='1';preview.style.left='100px';preview.style.top='100px';
      quoteSourcePreviewState.pinned=true;quoteSourcePreviewState.key='rate:test';
    });
    const header=page.locator('#quote-source-preview .quote-source-preview-head');
    const box=await header.boundingBox();
    const before=await page.locator('#quote-source-preview').evaluate(node=>({left:node.getBoundingClientRect().left,top:node.getBoundingClientRect().top}));
    await page.mouse.move(box.x+40,box.y+12);
    await page.mouse.down();
    await page.mouse.move(box.x+180,box.y+82,{steps:5});
    await page.mouse.up();
    const after=await page.locator('#quote-source-preview').evaluate(node=>({left:node.getBoundingClientRect().left,top:node.getBoundingClientRect().top,visible:!node.hidden}));
    assert.ok(after.left>before.left+100 && after.top>before.top+50,'pinned preview can be dragged by its header');
    await page.mouse.click(900,650);
    assert.equal(await page.locator('#quote-source-preview').isVisible(),true,'outside click does not close a pinned preview');
    await page.locator('#quote-source-preview .quote-source-preview-close').click();
    assert.equal(await page.locator('#quote-source-preview').isHidden(),true,'close button closes the pinned preview');
    console.log('PASS: source preview stays pinned, drags by its header, ignores outside clicks, and closes explicitly.');
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
