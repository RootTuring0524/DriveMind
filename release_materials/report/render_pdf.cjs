// Render the S6 technical report HTML to PDF with Chromium/Edge via Playwright.
// Usage (from repository root, with NODE_PATH pointing at frontend/node_modules):
//   node release_materials/report/render_pdf.cjs <report.html> <report.pdf> [qa-dir]
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');

(async () => {
  const htmlPath = path.resolve(process.argv[2]);
  const pdfPath = path.resolve(process.argv[3]);
  const qaDir = process.argv[4] ? path.resolve(process.argv[4]) : null;
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const page = await browser.newPage({ viewport: { width: 794, height: 1123 },
                                          deviceScaleFactor: 2 });
  await page.goto('file:///' + htmlPath.replace(/\\/g, '/'), { waitUntil: 'load' });
  await page.evaluate(async () => {
    await document.fonts.ready;
    const images = Array.from(document.images);
    await Promise.all(images.map(img => img.complete ? Promise.resolve() :
      new Promise(resolve => { img.onload = resolve; img.onerror = resolve; })));
  });
  if (qaDir) {
    fs.mkdirSync(qaDir, { recursive: true });
    const pages = await page.locator('.page').count();
    for (let i = 0; i < pages; i++) {
      await page.locator('.page').nth(i).screenshot({ path: path.join(qaDir, `page-${i + 1}.png`) });
    }
    console.log('qa-pages', pages);
  }
  await page.pdf({
    path: pdfPath,
    printBackground: true,
    preferCSSPageSize: true,
    displayHeaderFooter: false,
    margin: { top: '0', right: '0', bottom: '0', left: '0' },
  });
  await browser.close();
  const stat = fs.statSync(pdfPath);
  console.log('pdf', pdfPath, 'bytes', stat.size);
})().catch(err => { console.error(err); process.exit(1); });
