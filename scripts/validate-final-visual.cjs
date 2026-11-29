// Run against the disposable validation API, passing its ignored output directory.
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
let browser;
let lastPage;
let outputDirectory;

(async () => {
  const out = path.resolve(process.argv[2]);
  outputDirectory = out;
  const token = JSON.parse(fs.readFileSync(path.join(out, 'browser-token.json'), 'utf8'));
  const fixtures = JSON.parse(fs.readFileSync(path.join(out, 'visual-fixtures.json'), 'utf8'));
  browser = await chromium.launch({ headless: true,
    executablePath: process.env.CHROME_EXECUTABLE || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    args: ['--enable-unsafe-swiftshader'] });
  const evidence = [];
  for (const viewport of [{ width: 1440, height: 1000 }, { width: 390, height: 844 }]) {
    const context = await browser.newContext({ viewport });
    await context.addInitScript(value => localStorage.setItem('auth_tokens', JSON.stringify(value)), token);
    // Visual replay uses the real persisted fixture, avoiding parallel solver jobs.
    await context.route('**/api/v1/**', route => {
      const key = new URL(route.request().url()).pathname.split('/api/v1')[1];
      return route.fulfill({ status: fixtures[key] ? 200 : 404, contentType: 'application/json',
        headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*',
          'Access-Control-Allow-Methods': 'GET, POST, OPTIONS' }, body: JSON.stringify(fixtures[key] ?? {}) });
    });
    await context.addInitScript(() => {
      const frame = window.requestAnimationFrame.bind(window);
      window.requestAnimationFrame = callback => frame(time => setTimeout(() => callback(time), 200));
    });
    const page = await context.newPage();
    lastPage = page;
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(process.env.VALIDATION_URL || 'http://localhost:3000', { waitUntil: 'networkidle' });
    await page.locator('nav.module-nav').waitFor({ state: 'attached' });
    const modules = ['Contexto', 'Cómo se calcula el plan', 'Optimización de producción', 'Antes vs.'];
    if (process.env.VALIDATE_WEBGL === '1') modules.push('Simulador 3D');
    for (const name of modules) {
      if (viewport.width < 821) await page.getByRole('button', { name: 'Abrir menú', exact: true }).click();
      const button = page.locator('nav.module-nav button').filter({ hasText: name }).first();
      await button.click();
      await page.locator('#module-content h1').waitFor();
      if (name === 'Antes vs.') await page.getByRole('heading', { name: /Comparación Principal/ }).waitFor({ timeout: 180000 });
      if (name === 'Simulador 3D') {
        await page.getByRole('button', { name: 'Reproducir secuencia del plan' }).waitFor({ timeout: 180000 });
        await page.getByRole('button', { name: 'Reproducir secuencia del plan' }).click();
        await page.locator('canvas').first().waitFor();
      }
      await page.waitForTimeout(1200);
      if (name === 'Simulador 3D') {
        await page.waitForTimeout(2000);
        await page.locator('.factory-canvas').screenshot({ path: path.join(out, `${viewport.width}-scene.png`) });
      }
      const dimensions = await page.evaluate(() => ({ viewport: innerWidth, content: document.documentElement.scrollWidth }));
      const file = `${viewport.width}-${name.replace(/[^a-zA-Z0-9]/g, '_')}.png`;
      await page.screenshot({ path: path.join(out, file), fullPage: true });
      evidence.push({ module: name, viewport, dimensions, screenshot: file, errors: [...errors] });
      fs.writeFileSync(path.join(out, 'visual-evidence.json'), JSON.stringify(evidence, null, 2));
      if (errors.length) throw new Error(`Browser errors: ${errors.join('; ')}`);
      if (dimensions.content > dimensions.viewport + 1) throw new Error(`Page overflows: ${name} ${JSON.stringify(dimensions)}`);
    }
    await context.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(out, 'visual-evidence.json'), JSON.stringify(evidence, null, 2));
  console.log(JSON.stringify(evidence));
})().catch(async error => {
  if (lastPage && !lastPage.isClosed()) await lastPage.screenshot({ path: path.join(outputDirectory, 'visual-failure.png') }).catch(() => {});
  console.error(error.message); process.exitCode = 1;
})
  .finally(async () => { if (browser) await browser.close(); });
