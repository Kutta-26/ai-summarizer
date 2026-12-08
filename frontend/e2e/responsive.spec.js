import { test, expect } from '@playwright/test';

const VIEWPORTS = [
  { name: 'mobile-390', width: 390, height: 844 },
  { name: 'sm-640', width: 640, height: 900 },
  { name: 'tablet-768', width: 768, height: 1024 },
  { name: 'desktop-1280', width: 1280, height: 800 },
];

test.describe('Responsive Layout & Summary Rendering Verification', () => {
  test.beforeEach(async ({ page }) => {
    await page.route('**/health', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'Running' }),
      });
    });
  });

  for (const vp of VIEWPORTS) {
    test(`No horizontal overflow and accessible navbar/summary controls at ${vp.width}px`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });

      await page.route('**/summarize', async (route) => {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            summary:
              '**Overview:** Revenue increased by **25%** across enterprise tiers.\n\n- **Key driver:** Automated ingestion\n- **Next step:** Scale deployment',
          }),
        });
      });

      await page.goto('/');

      // 1. Check horizontal overflow on initial load
      const initialOverflow = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }));
      expect(initialOverflow.scrollWidth).toBeLessThanOrEqual(initialOverflow.innerWidth);

      // 2. Check navbar, status pill, and refresh button bounds
      const navbarBox = await page.locator('.navbar').boundingBox();
      const statusPillBox = await page.locator('.status-pill').boundingBox();
      const refreshBtn = page.locator('button[title="Refresh Backend Status"]');
      await expect(refreshBtn).toBeVisible();
      const refreshBox = await refreshBtn.boundingBox();

      expect(navbarBox).not.toBeNull();
      expect(statusPillBox).not.toBeNull();
      expect(refreshBox).not.toBeNull();
      expect(navbarBox.x + navbarBox.width).toBeLessThanOrEqual(vp.width + 1);
      expect(statusPillBox.x + statusPillBox.width).toBeLessThanOrEqual(vp.width + 1);
      expect(refreshBox.x).toBeGreaterThanOrEqual(0);
      expect(refreshBox.x + refreshBox.width).toBeLessThanOrEqual(vp.width + 1);

      // 3. Upload a file with a long filename and generate summary
      await page.locator('input[type="file"]').first().setInputFiles({
        name: 'enterprise_quarterly_performance_review_2026_final.txt',
        mimeType: 'text/plain',
        buffer: Buffer.from('Enterprise quarterly performance review content.'),
      });
      await page.locator('button[type="submit"]').click();

      const summaryCard = page.locator('.summary-card');
      await expect(summaryCard).toBeVisible();

      // 4. Verify no horizontal overflow with summary rendered
      const summaryOverflow = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }));
      expect(summaryOverflow.scrollWidth).toBeLessThanOrEqual(summaryOverflow.innerWidth);

      // 5. Verify summary header, title, Copy, and Download buttons fit in viewport
      const headerBox = await page.locator('.summary-header').boundingBox();
      const copyBtn = page.locator('.btn-action', { hasText: 'Copy' });
      const downloadBtn = page.locator('.btn-action', { hasText: 'Download' });
      await expect(copyBtn).toBeVisible();
      await expect(downloadBtn).toBeVisible();

      const copyBox = await copyBtn.boundingBox();
      const downloadBox = await downloadBtn.boundingBox();

      expect(headerBox.x + headerBox.width).toBeLessThanOrEqual(vp.width + 1);
      expect(copyBox.x).toBeGreaterThanOrEqual(0);
      expect(copyBox.x + copyBox.width).toBeLessThanOrEqual(vp.width + 1);
      expect(downloadBox.x).toBeGreaterThanOrEqual(0);
      expect(downloadBox.x + downloadBox.width).toBeLessThanOrEqual(vp.width + 1);
    });
  }

  test('All navigation tabs fit without horizontal overflow at 390px', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/');

    const tabLabels = [
      'Single Document',
      'Key Points',
      'Multi-Document',
      'Compare Documents',
      'Audio / Video',
      'Update Summary',
      'Hierarchical',
      'YouTube Video',
    ];

    for (const label of tabLabels) {
      await page.locator('.tab-btn', { hasText: label }).click();
      const overflow = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }));
      expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.innerWidth);
    }
  });
});
