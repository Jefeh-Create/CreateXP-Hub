const { chromium } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({channel:'chrome', headless:true});
  try {
    const page = await browser.newPage({isMobile:true, hasTouch:true});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.setDefaultTimeout(6000);
    const project = process.argv[2] + '/?project=';
    await page.goto(project + 'mycohub#project-overview');
    const card = page.locator('.cxp-need-link').first();
    await card.waitFor();
    await card.locator('.cxp-need-action').evaluate(el => { el.textContent = 'longAction'.repeat(18); });
    for (const width of [360,412,915,980,1280]) {
      await page.setViewportSize({width, height:800});
      const sizes = await card.evaluate(el => [document.documentElement.scrollWidth, innerWidth,
        el.querySelector('.cxp-need-main').clientWidth, el.clientWidth, el.scrollWidth]);
      console.log(width, sizes);
      assert(sizes[0] <= sizes[1]+1 && sizes[2] >= 160 && sizes[4] <= sizes[3]+1);
    }
    await page.setViewportSize({width:412,height:860});
    await page.goto(project + 'mycoquest-undergrowth#project-overview');
    await page.getByText('Managed in Studio').first().waitFor();
    assert(!/8792|MycoHub not running/.test(await page.locator('body').innerText()));
    const desktop = await browser.newPage({ viewport: {width:1024,height:800} });
    desktop.setDefaultTimeout(7000);
    for (const route of ['hub-directives','hub-desk']) {
      await desktop.goto(project + 'mycohub#' + route);
      const field = desktop.locator('.hub-stack textarea, .hub-stack input[type=text]').first();
      await field.waitFor({state:'attached'});
      for (const width of [961,1024,1025]) {
        await desktop.setViewportSize({width,height:800});
        assert(await desktop.locator('#nav').isVisible());
        assert(!await desktop.locator('#navToggle').isVisible());
        if (width <= 1024) assert(await field.evaluate(el => parseFloat(getComputedStyle(el).fontSize) >= 16));
      }
      if (route === 'hub-directives') {
        const history = await desktop.locator('.hub-directive-history').first().textContent();
        assert(history.includes('acknowledged by') && !history.includes('Acknowledgement is pending'));
      }
    }
    await desktop.close();
    await page.goto(project + 'mycohub#hub-tasks');
    const cp = page.locator('form[data-hub-form="checkpoint"]').first();
    const summary = page.getByText('Record a verified checkpoint',{exact:true}).first();
    await summary.waitFor();
    for (const width of [360,412,860,915,980,1024]) {
      await page.setViewportSize({width, height:width >= 860 ? 412 : 860});
      const nav = page.locator('#navToggle');
      await nav.click();
      await page.locator('#nav.open').waitFor();
      await nav.click();
      const metrics = await summary.evaluate(el => [el.offsetHeight, parseFloat(getComputedStyle(el).fontSize),
        document.documentElement.scrollWidth, innerWidth]);
      console.log(width, 'assignment', metrics);
      assert(metrics[0] >= 44 && metrics[1] >= 16 && metrics[2] <= metrics[3]+1);
    }
    await page.setViewportSize({width:412,height:860});
    await summary.focus();
    await page.keyboard.press('Enter');
    await page.keyboard.press('Tab');
    assert(await cp.evaluate(el => el.contains(document.activeElement)));
    for (const [name,value] of Object.entries({completed:'Mobile checks',outstanding:'Review',blocker:'None',
        nextAction:'Close',evidence:'Browser fixture'})) await cp.locator('[name='+name+']').fill(value);
    const work = await page.locator('.hub-work-item').first().innerText();
    assert(work.includes('Delivered · Acknowledged by') && !work.includes('Acknowledgement is pending'));
    const ack = page.locator('.hub-directive-history li').filter({hasText:'Acknowledged by'}).first();
    assert.equal(await ack.locator('.chip').textContent(), 'Agent');
    await cp.locator('button[type=submit]').click();
    await page.getByText('Complete non-development work',{exact:true}).first().click();
    const form = page.locator('form[data-hub-form="complete"]').first();
    await form.locator('[name=outcome]').fill('Fixture closed');
    await form.locator('[name=evidence]').fill('Browser fixture');
    await form.locator('[name=noDeliverable]').check();
    page.once('dialog', dialog => dialog.accept());
    await form.locator('button[type=submit]').click();
    await page.getByText('Operational work completed',{exact:true}).waitFor();
    await page.reload();
    await page.getByText('Fixture closed',{exact:true}).waitFor();
    assert.equal(await cp.count(),0);
    await page.goto(project + 'mycohub#project-overview');
    await page.getByText('Operational work completed: Mobile operation readiness test',{exact:true}).first().waitFor();
    assert.deepEqual(errors,[]);
    console.log('Browser checks passed');
  } finally { await browser.close(); }
})().catch(e => {console.error(e); process.exitCode=1;});
