import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

process.loadEnvFile(fileURLToPath(new URL('../../.env', import.meta.url)));
const base = 'http://localhost';
const roles = [
  ['Phục vụ', 'waiter1', process.env.DEMO_USER_PASSWORD],
  ['Pha chế', 'barista1', process.env.DEMO_USER_PASSWORD],
  ['Thu ngân', 'cashier1', process.env.DEMO_USER_PASSWORD],
  ['Quản trị', process.env.ADMIN_USERNAME, process.env.ADMIN_PASSWORD],
];

async function openDemo() {
  if (roles.some(([, user, password]) => !user || !password)) {
    throw new Error(
      'Kiểm tra ADMIN_USERNAME, ADMIN_PASSWORD và DEMO_USER_PASSWORD trong .env.'
    );
  }
  const response = await fetch(base + '/health', {
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok)
    throw new Error('Gateway chưa sẵn sàng. Kiểm tra docker compose ps.');
  const browser = await chromium.launch({ channel: 'msedge', headless: false });
  try {
    const windows = new Set();
    const openPages = new Set();
    let finish;
    const closed = new Promise((resolve) => {
      finish = resolve;
    });
    browser.on('disconnected', finish);
    for (const [idx, [role, username, password]] of roles.entries()) {
      const context = await browser.newContext({
        viewport: null,
        locale: 'vi-VN',
      });
      const page = await context.newPage();
      openPages.add(page);
      page.on('close', () => {
        openPages.delete(page);
        if (!openPages.size) finish();
      });
      const cdp = await context.newCDPSession(page);
      const { windowId } = await cdp.send('Browser.getWindowForTarget');
      if (windows.has(windowId))
        throw new Error('Edge chưa tạo đủ cửa sổ riêng.');
      windows.add(windowId);
      const area = await page.evaluate(() => ({
        x: screen.availLeft || 0,
        y: screen.availTop || 0,
        w: screen.availWidth,
        h: screen.availHeight,
      }));
      const width = Math.floor(area.w / 2),
        height = Math.floor(area.h / 2);
      await cdp.send('Browser.setWindowBounds', {
        windowId,
        bounds: { windowState: 'normal' },
      });
      await cdp.send('Browser.setWindowBounds', {
        windowId,
        bounds: {
          left: area.x + (idx % 2) * width,
          top: area.y + Math.floor(idx / 2) * height,
          width,
          height,
        },
      });
      await page.goto(base);
      await page.locator('#username').fill(username);
      await page.locator('#password').fill(password);
      await page.getByRole('button', { name: 'Vào quầy làm việc' }).click();
      await page.locator('.account small').filter({ hasText: role }).waitFor();
      if (role === 'Phục vụ') {
        await page.locator('.table-card').first().waitFor();
        const table = page
          .locator('.table-card')
          .filter({ hasText: 'Bàn trống' })
          .first();
        if (await table.count()) {
          await table.click();
          await page
            .getByRole('button', { name: 'Gọi món', exact: true })
            .click();
          await page.locator('.product img').first().waitFor();
        }
      } else if (role === 'Quản trị') {
        await page
          .getByRole('heading', { name: 'Quản lý món', exact: true })
          .waitFor();
      }
      const { bounds } = await cdp.send('Browser.getWindowBounds', {
        windowId,
      });
      console.log(
        role +
          ' · ' +
          username +
          ' · ' +
          bounds.left +
          ',' +
          bounds.top +
          ' · ' +
          bounds.width +
          '×' +
          bounds.height
      );
    }
    console.log(
      'Bốn cửa sổ đã sẵn sàng. Đóng bốn cửa sổ hoặc nhấn Ctrl+C để kết thúc.'
    );
    await closed;
  } finally {
    await browser.close();
  }
}

openDemo().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
