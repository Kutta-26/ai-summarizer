import { test, expect } from '@playwright/test';

test.describe('SummaryResult Markdown Bold & Safety Rendering', () => {
  test.beforeEach(async ({ page }) => {
    await page.route('**/health', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'Running' }),
      });
    });
  });

  async function submitWithMockSummary(page, mockSummary) {
    await page.route('**/summarize', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ summary: mockSummary }),
      });
    });

    await page.goto('/');
    await page.locator('input[type="file"]').first().setInputFiles({
      name: 'summary_test.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('Sample source document content.'),
    });
    await page.locator('button[type="submit"]').click();
    await expect(page.locator('.summary-card')).toBeVisible();
  }

  test('Renders ordinary text without strong tags and preserves line breaks', async ({ page }) => {
    const plain = 'First line of plain text.\nSecond line of plain text.';
    await submitWithMockSummary(page, plain);

    const content = page.locator('.summary-content');
    await expect(content.locator('strong')).toHaveCount(0);
    await expect(content.locator('br')).toHaveCount(1);
    await expect(content).toContainText('First line of plain text.');
    await expect(content).toContainText('Second line of plain text.');
  });

  test('Renders single and multiple bold spans across paragraphs, bullets, and tables', async ({ page }) => {
    const markdown = [
      '**Overview:** Revenue grew by **25%** while latency dropped to **42ms**.',
      '',
      '- **Driver:** Automated **pipeline** orchestration',
      '',
      '| **Metric** | **Value** |',
      '| --- | --- |',
      '| Uptime | **99.9%** |',
    ].join('\n');

    await submitWithMockSummary(page, markdown);

    const content = page.locator('.summary-content');
    const strongTexts = await content.locator('strong').allInnerTexts();
    expect(strongTexts).toEqual([
      'Overview:',
      '25%',
      '42ms',
      'Driver:',
      'pipeline',
      'Metric',
      'Value',
      '99.9%',
    ]);
    await expect(content).not.toContainText('**');
  });

  test('Keeps malformed bold markers literal and escapes HTML safely', async ({ page }) => {
    const malformed = [
      'Unclosed **bold marker stays literal.',
      '',
      'Empty **** and whitespace **   ** stay literal, while **<img src=x onerror=alert(1)>** is escaped.',
    ].join('\n');

    await submitWithMockSummary(page, malformed);

    const content = page.locator('.summary-content');
    await expect(content).toContainText('Unclosed **bold marker stays literal.');
    await expect(content).toContainText('Empty **** and whitespace **   ** stay literal');
    await expect(content.locator('img')).toHaveCount(0);
    const strongTexts = await content.locator('strong').allInnerTexts();
    expect(strongTexts).toEqual(['<img src=x onerror=alert(1)>']);
  });

  test('Preserves copy and download functionality with raw summary text', async ({ page, context }) => {
    await context.grantPermissions(['clipboard-read', 'clipboard-write']);
    const markdown = '**Key Result:** Growth reached **30%**.';
    await submitWithMockSummary(page, markdown);

    await page.locator('.btn-action', { hasText: 'Copy' }).click();
    await expect(page.locator('.btn-action', { hasText: 'Copied' })).toBeVisible();
    const copied = await page.evaluate(() => navigator.clipboard.readText());
    expect(copied).toBe(markdown);

    const downloadPromise = page.waitForEvent('download');
    await page.locator('.btn-action', { hasText: 'Download' }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toMatch(/^summary-\d+\.txt$/);
  });
});
