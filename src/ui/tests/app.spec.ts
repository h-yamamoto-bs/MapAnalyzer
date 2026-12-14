import { test, expect, Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

test.beforeEach(async ({ page }) => {
  page.on('pageerror', (e) => {
    throw e
  })
  await page.goto('/#token=local-playwright-test')
  await expect(page.locator('footer')).toContainText('50 区間')
})
async function example(page: Page, name: string) {
  await page.getByRole('button', { name: '図面を開く', exact: true }).click()
  await page.getByText(name, { exact: true }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
}
async function clickNode(page: Page, id: number) {
  const node = page.locator('[data-node="' + id + '"] circle').last()
  await node.click()
}
async function saved(page: Page, text: string) {
  const event = page.waitForEvent('download')
  await page.getByText(text, { exact: true }).click()
  const file = await event
  return await file.path()
}
test('switch methods and compare', async ({ page }) => {
  await page.getByText('手法比較', { exact: true }).click()
  await expect(page.locator('.cards article')).toHaveCount(10)
  await page.getByRole('button', { name: '連続ピクセルを表示' }).click()
  await expect(page.getByLabel('解析手法', { exact: true })).toHaveValue('pixel')
  await page.getByLabel('解析手法', { exact: true }).selectOption('vector')
  await page.getByLabel('ライン 01を非表示').click()
  await expect(page.getByLabel('ライン 01を表示')).toBeVisible()
  await page.getByLabel('すべて表示', { exact: true }).click()
  await page.getByRole('button', { name: '拡大', exact: true }).click()
  await expect(page.locator('.zoom')).toContainText('125%')
})
test('gap repair, undo, project roundtrip and simulation', async ({ page }) => {
  await example(page, '断線のある幹線')
  await expect(page.locator('.check')).toContainText('断線候補 1')
  await page.locator('.check').click()
  await page.getByRole('button', { name: '接続', exact: true }).click()
  await expect(page.getByRole('dialog')).toContainText('断線候補 ・ 0 件')
  await page.keyboard.press('Escape')
  await expect(page.locator('footer')).toContainText('52 区間')
  await page.getByLabel('元に戻す').click()
  await expect(page.locator('.check')).toContainText('断線候補 1')
  await page.getByLabel('やり直す').click()
  await expect(page.locator('.check')).toContainText('未到達 0')
  await page.getByText('保存・書き出し', { exact: true }).click()
  const path = await saved(page, 'プロジェクトを保存（.map.json）')
  const json = JSON.parse(await readFile(path, 'utf8'))
  expect(json.doc.results.vector.graph.edges.filter((e: { manual: boolean }) => e.manual)).toHaveLength(1)
  await page.getByText('図面を開く', { exact: true }).click()
  await page
    .locator('input[type=file]')
    .setInputFiles({ name: 'saved.map.json', buffer: await readFile(path), mimeType: 'application/json' })
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.locator('footer')).toContainText('52 区間')
  await page.getByText('3D シミュレーション', { exact: true }).click()
  await expect(page.locator('.three canvas')).toBeVisible()
  await page.getByText('シミュレーション実行').click()
  await expect(page.locator('.timeline')).toContainText('合計放流量')
  await page.getByLabel('一時停止').click()
  await page.getByLabel('時刻').fill('110')
  await expect(page.locator('.timeline')).toContainText('440 / 600')
  await page.getByLabel('表示区間').selectOption({ index: 1 })
  await expect(page.locator('.probe')).toContainText('水深')
  const inp = await readFile(await saved(page, 'SWMM 入力ファイル'), 'utf8')
  expect(inp).toContain('DYNWAVE')
})
test('draw then remove a branch, split pipe and separate crossing', async ({ page }) => {
  await page.keyboard.press('d')
  const r = await page.locator('.drawing').boundingBox()
  await page.mouse.click(r!.x + 80, r!.y + 30)
  await expect(page.locator('[data-node]')).toHaveCount(48)
  await page.mouse.click(r!.x + 210, r!.y + 30)
  await expect(page.locator('[data-node]')).toHaveCount(49)
  await page.keyboard.press('Escape')
  await page.mouse.click(r!.x + 145, r!.y + 30)
  await page.keyboard.press('Delete')
  await expect(page.locator('[data-node]')).toHaveCount(47)
  await page.getByLabel('区間に点を追加', { exact: true }).click()
  await page.mouse.click(r!.x + (r!.width * 230) / 1800, r!.y + (r!.height * 315) / 1200)
  await expect(page.locator('[data-node]')).toHaveCount(48)
  await page.keyboard.press('Escape')
  const n = await page
    .locator('[data-node]')
    .evaluateAll((items) =>
      items.find((el) => el.getAttribute('transform')?.includes('310 315'))?.getAttribute('data-node'),
    )
  await clickNode(page, Number(n))
  await page.getByText('交差する管を分離').click()
  await expect(page.locator('[data-node]')).toHaveCount(49)
  await page.getByText('重なる点を再接続').click()
  await expect(page.locator('[data-node]')).toHaveCount(48)
})
test('multipage settings, exports and malformed file', async ({ page }) => {
  await example(page, '複数ページの図面')
  await page.getByText('解析設定', { exact: true }).click()
  await page.getByLabel('ページ（全 5 ページ）').fill('3')
  await page.getByText('全手法で再解析').click()
  await expect(page.locator('.filename')).toContainText('3 / 5 ページ')
  await page.getByText('保存・書き出し', { exact: true }).click()
  const path = await saved(page, '原図と全ラインの重ね合わせ（PNG）')
  expect((await readFile(path)).subarray(1, 4).toString()).toBe('PNG')
  await page.getByText('図面を開く', { exact: true }).click()
  await page
    .locator('input[type=file]')
    .setInputFiles({ name: 'bad.pdf', buffer: Buffer.from('bad'), mimeType: 'application/pdf' })
  await expect(page.getByRole('alert')).toContainText('図面を読めません')
})
test('no outbound resources and in-place manual snapping', async ({ page }) => {
  const outside: string[] = []
  page.on('request', (req) => {
    if (/^https?:/.test(req.url()) && !req.url().startsWith('http://127.0.0.1:18768/'))
      outside.push(req.url())
  })
  await example(page, '断線のある幹線')
  const ends = await page
    .locator('[data-node]')
    .evaluateAll((items) =>
      items
        .filter((el) => /translate\((1040|1069) 898\)/.test(el.getAttribute('transform') ?? ''))
        .map((el) => Number(el.getAttribute('data-node'))),
    )
  expect(ends).toHaveLength(2)
  await page.keyboard.press('c')
  await clickNode(page, ends[0])
  await clickNode(page, ends[1])
  await expect(page.locator('.check')).toContainText('未到達 0')
  expect(outside).toEqual([])
})
test('synchronized comparison and PDF stroke selection', async ({ page }) => {
  await page.getByText('手法比較', { exact: true }).click()
  await page.getByText('2 枚を同期比較').click()
  await page.getByLabel('右の手法').selectOption('raw')
  const panes = page.locator('.pair-pane>svg')
  const original = await panes.first().getAttribute('viewBox')
  await panes.first().hover()
  await page.mouse.wheel(0, -340)
  await expect(panes.first()).not.toHaveAttribute('viewBox', original!)
  expect(await panes.last().getAttribute('viewBox')).toBe(await panes.first().getAttribute('viewBox'))
  await page.getByText('一覧に戻る').click()
  await page.getByText('解析設定', { exact: true }).click()
  await page.locator('summary').click()
  await page.getByText('#181818 3.500 pt 実線', { exact: false }).first().click()
  await page.getByText('全手法で再解析').click()
  await expect(page.locator('footer')).toContainText('50 区間')
  await expect(page.getByRole('dialog')).toHaveCount(0)
})

test('inspect loops and merge a suggested repair from the focused point', async ({ page }) => {
  await page.locator('.check').click()
  await expect(page.getByRole('dialog')).toContainText('独立閉路 4 個')
  await page.getByText('閉路を強調').click()
  await expect(page.locator('.work line[stroke="#d04a23"]')).toHaveCount(12)
  await page.locator('.hint').click()
  await example(page, '断線のある幹線')
  await page.locator('.check').click()
  await page.getByRole('button', { name: '確認', exact: true }).click()
  await page.locator('.inspector button.primary').first().click()
  await expect(page.locator('.check')).toContainText('未到達 0')
})
