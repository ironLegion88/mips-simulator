import type { Locator, Page } from '@playwright/test';
import { draft, expect, open, test } from './test';

// What the pages say, kept as text. After an intended change: npm run test:pages -- texts --update-snapshots, then read the diff

/**
 * The visible text of a part of the page, a line for each row or paragraph, and then the names that only a screen reader
 * or a tooltip gives. Bits, cycles and other short pieces that follow each other share a line.
 */
const say = (part: Locator) => part.evaluate((el) => {
  const tidy = (text: string) => text.replace(/[\s\u00a0]+/g, ' ').trim();
  const names = [...el.querySelectorAll('[aria-label], [title]')].map((e) => `[${tidy(e.getAttribute('aria-label') ?? e.getAttribute('title')!)}]`);
  const lines: string[] = [];
  let short = false;
  for (const line of (el as HTMLElement).innerText.split('\n').map(tidy).filter(Boolean)) {
    if (short && line.length < 4) lines[lines.length - 1] += ` ${line}`; else lines.push(line);
    short = line.length < 4;
  }
  return [...lines, ...names].join('\n');
});

/** Everything the pages say about the program where it is now. */
async function sayAll(page: Page) {
  const parts: string[] = [], main = page.locator('#content');
  const add = async (title: string, part: Locator) => parts.push(`== ${title}\n${await say(part)}\n`);
  await add('Status', page.locator('header [role=status]'));
  await add('Code: the instruction', main.locator('> div').first());
  for (const tab of ['Registers', 'Stack', 'Data', 'Console', 'FPU', 'CP0']) {
    await page.getByRole('tab', { name: tab }).click();
    await add(`Code: ${tab}`, page.getByRole('tabpanel', { name: tab }));
  }
  for (const [name, heading] of [['Datapath', 'Five-stage pipeline'], ['Memory', 'Memory'], ['Profile', 'Run profile']]) {
    await page.getByRole('link', { name, exact: true }).first().click();
    await expect(page.getByRole('heading', { name: heading, exact: true })).toHaveCount(1);
    await add(name, page.getByRole('main'));
  }
  return parts.join('\n');
}

test('an integer program', async ({ page }) => {
  await open(page, '/?example=factorial&step=25&input=5');
  expect(await sayAll(page)).toMatchSnapshot('texts-integer.txt');
});

test('a floating-point program', async ({ page }) => {
  await open(page, '/?example=average&step=8');
  expect(await sayAll(page)).toMatchSnapshot('texts-float.txt');
});

test('a program that stops with an exception', async ({ page }) => {
  await draft(page, '.data\nvalue: .word 7\n.text\nmain:\n    la    $t0, value\n    lw    $t1, 0($t0)\n    mult  $t1, $t1\n    lw    $t2, 2($t0)\n');
  await open(page, '/');
  await page.keyboard.press('F5');
  await expect(page.locator('header [role=status]')).toHaveText(/^Stopped with an error/);
  expect(await sayAll(page)).toMatchSnapshot('texts-exception.txt');
});

test('what the console asks for', async ({ page }) => {
  const kinds = [[5, '-3'], [6, '2.5'], [7, '1e3'], [8, 'word'], [12, 'x']] as const;
  // Before each read the program prints its number, which says that the page has come to it
  const read = kinds.map(([n]) => `    li    $a0, ${n}\n    li    $v0, 1\n    syscall\n    la    $a0, room\n    li    $a1, 8\n    li    $v0, ${n}\n    syscall\n`);
  await draft(page, `.data\nroom: .space 8\n.text\nmain:\n${read.join('')}    li    $v0, 10\n    syscall\n`);
  await open(page, '/');
  await page.keyboard.press('F5');
  const asked: string[] = [], input = page.getByRole('textbox', { name: /^The program is waiting for/ }), status = page.locator('header [role=status]');
  for (const [n, answer] of kinds) {
    await expect(page.getByRole('log')).toHaveText(new RegExp(`(^|\\s)${n}$`));
    asked.push(`${n}: ${await status.textContent()}\n${await say(page.getByRole('tabpanel', { name: 'Console' }))}\n`);
    await input.fill(answer);
    await input.press('Enter');
    await expect(status).toHaveText(/^Paused/);
    await page.keyboard.press('F5');
  }
  await expect(status).toHaveText(/^Finished/);
  expect(asked.join('\n')).toMatchSnapshot('texts-console.txt');
});

test('Learn', async ({ page }) => {
  await open(page, '/learn');
  await page.locator('details').evaluateAll((all) => all.forEach((d) => { (d as HTMLDetailsElement).open = true; }));
  expect(await say(page.getByRole('main'))).toMatchSnapshot('texts-learn.txt');
});

test('the bits of a word in every format', async ({ page }) => {
  await draft(page, 'main:\n    add   $t0, $t1, $t2\n    sll   $t0, $t1, 3\n    lw    $t0, -4($sp)\n    beq   $t0, $t1, main\n    bgez  $t0, main\n    jal   main\n    add.d $f2, $f4, $f6\n    c.lt.s $f0, $f1\n    bc1t  main\n    mfc1  $t0, $f2\n    mfc0  $t0, $14\n    eret\n    syscall\n');
  await open(page, '/convert');
  const words = page.getByRole('radio', { name: /^Read the bits of/ }), said = [await say(page.getByRole('main'))];
  for (let i = 1; i < await words.count(); i++) {
    await words.nth(i).check({ force: true });
    said.push(await say(page.getByRole('region', { name: 'Bit fields of the selected word' })));
  }
  expect(said.join('\n\n')).toMatchSnapshot('texts-bits.txt');
});

test('the help and the colouring of the editor', async ({ page }) => {
  await open(page, '/?example=factorial');
  const said: string[] = [], line = (text: string) => page.locator('.view-line', { hasText: text }).first();
  for (const [text, word] of [['addi $sp, $sp, -8', 'addi'], ['addi $sp, $sp, -8', '$sp'], ['la $a0, prompt', 'la'], ['jal fact', 'jal'], ['sw $ra', '$ra']]) {
    const hover = page.locator('.monaco-hover-content').filter({ visible: true });
    await page.mouse.move(0, 0);
    await expect(hover).toHaveCount(0);
    const token = line(text).getByText(word, { exact: true }).first(); // with the spaces before it
    await token.hover({ position: { x: (await token.boundingBox())!.width - 4, y: 9 } });
    await expect(hover).toBeVisible();
    said.push(`${word}: ${await say(hover)}\n`);
  }
  said.push(await page.evaluate(() => {
    const { editor } = (window as unknown as { monaco: { editor: { getModels(): { getValue(): string; getLanguageId(): string }[]; tokenize(text: string, id: string): { offset: number; type: string }[][] } } }).monaco;
    const model = editor.getModels()[0], id = model.getLanguageId(), lines = model.getValue().split('\n');
    return editor.tokenize(model.getValue(), id).map((tokens, i) => tokens
      .map((t, k) => [lines[i].slice(t.offset, tokens[k + 1]?.offset).trim(), t.type.replace(`.${id}`, '')]).filter(([text]) => text)
      .map(([text, type]) => `${text} <${type}>`).join(' ')).join('\n');
  }));
  expect(said.join('\n')).toMatchSnapshot('texts-editor.txt');
});
