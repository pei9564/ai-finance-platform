// Never emit transcript text, existing job lists or browser traces.
const { chromium } = require('playwright');
const { createHash } = require('node:crypto');
const [base, topic, audio, timeout] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    await page.goto(base, {timeout: 15000});
    await page.locator('#tab-file').click();
    await page.locator('#file').setInputFiles(audio);
    await page.locator('#lang-file').selectOption('en');
    await page.locator('#topic-file').fill(topic);
    await page.locator('#panel-file details').evaluate(el => el.open = true);
    await page.locator('#batch-file').selectOption('1');
    const upload = page.waitForResponse(r => r.url() === base+'/transcribe_file' && r.request().method() === 'POST');
    await page.locator('#submit-file').click();
    const response = await upload;
    if (response.status() !== 202) throw Error();
    const {job_id, status} = await response.json();
    console.log(JSON.stringify({job_id, status}));
    await page.waitForFunction(() => document.querySelector('#result').value.trim().length > 0,
                               undefined, {timeout: Number(timeout)*1000});
    const value = await page.locator('#result').inputValue();
    console.log(JSON.stringify({hash: createHash('sha256').update(value.trim()).digest('hex')}));
  } finally {
    await browser.close();
  }
})().catch(() => { process.exitCode = 1; });
