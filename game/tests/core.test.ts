import { test } from 'node:test';
import assert from 'node:assert/strict';

import { alpha, burst, corners, step } from '../assets/scripts/core/confetti';
import { ENDING, endingRichText } from '../assets/scripts/core/ending';
import { completedLevels, gridLayout, localToUV, thumbPath } from '../assets/scripts/core/gallery';
import { hitObject, tapTarget } from '../assets/scripts/core/hitTest';
import { GameSession } from '../assets/scripts/core/session';
import { PhotoViewport } from '../assets/scripts/core/viewport';
import { Progress } from '../assets/scripts/core/progress';
import { Level, LevelObject, playlist, text } from '../assets/scripts/core/types';

const obj = (id: string, box: [number, number, number, number]): LevelObject =>
    ({ id, name: { en: id, zh: id }, fact: '', since: 2000, box });

const level = (objects: LevelObject[], traps: LevelObject[] = []): Level => ({
    format: 1, id: 'l', era: '1940s', year: 1946, title: { en: 'L' },
    image: { src: 'x', width: 1536, height: 2048 }, objects, traps,
});

test('tap target grows tiny boxes to the minimum size and pads big ones', () => {
    const aspect = 0.75;
    const small = tapTarget(obj('earbud', [0.5, 0.5, 0.01, 0.01]), aspect, { padding: 0.01, minSize: 0.08 });
    assert.ok(Math.abs(small.x1 - small.x0 - 0.08) < 1e-9);
    assert.ok(Math.abs(small.y1 - small.y0 - 0.08 * aspect) < 1e-9, 'same size in pixels vertically');
    const big = tapTarget(obj('tv', [0.1, 0.1, 0.4, 0.2]), aspect, { padding: 0.01, minSize: 0.08 });
    assert.ok(Math.abs(big.x0 - 0.09) < 1e-9 && Math.abs(big.x1 - 0.51) < 1e-9);
});

test('overlapping targets: the smallest wins', () => {
    const billboard = obj('billboard', [0.1, 0.1, 0.6, 0.4]);
    const phone = obj('phone', [0.3, 0.3, 0.05, 0.05]);
    assert.equal(hitObject([billboard, phone], 0.32, 0.32, 0.75)?.id, 'phone');
    assert.equal(hitObject([billboard, phone], 0.15, 0.15, 0.75)?.id, 'billboard');
    assert.equal(hitObject([billboard, phone], 0.9, 0.9, 0.75), null);
});

test('session: find everything to win; repeated taps are free', () => {
    const s = new GameSession(level([obj('a', [0.1, 0.1, 0.1, 0.1]), obj('b', [0.7, 0.7, 0.1, 0.1])]));
    assert.equal(s.tap(0.15, 0.15).kind, 'found');
    assert.equal(s.tap(0.15, 0.15).kind, 'already');
    assert.equal(s.hearts, 3);
    assert.equal(s.tap(0.75, 0.75).kind, 'found');
    assert.equal(s.status, 'won');
    assert.equal(s.stars(), 3);
    assert.equal(s.tap(0.5, 0.5).kind, 'ignored', 'no taps after the level ends');
});

test('session: misses cost hearts and three misses lose', () => {
    const s = new GameSession(level([obj('a', [0.1, 0.1, 0.1, 0.1])]));
    assert.equal(s.tap(0.9, 0.9).kind, 'miss');
    assert.equal(s.tap(0.9, 0.5).kind, 'miss');
    assert.equal(s.status, 'playing');
    assert.equal(s.tap(0.5, 0.9).kind, 'miss');
    assert.equal(s.status, 'lost');
    assert.equal(s.hearts, 0);
    assert.equal(s.stars(), 0);
});

test('session: traps cost a heart; taps outside the photo are ignored', () => {
    const s = new GameSession(level([obj('a', [0.1, 0.1, 0.1, 0.1])], [obj('radio', [0.6, 0.6, 0.2, 0.2])]));
    const r = s.tap(0.7, 0.7);
    assert.equal(r.kind, 'trap');
    assert.equal(s.hearts, 2);
    assert.equal(s.tap(-0.1, 0.5).kind, 'ignored');
    assert.equal(s.hearts, 2);
});

test('session: hints point at unfound objects and lower the star rating', () => {
    const s = new GameSession(level([obj('a', [0.1, 0.1, 0.1, 0.1]), obj('b', [0.7, 0.7, 0.1, 0.1])]), { hints: 1 });
    s.tap(0.15, 0.15);
    assert.equal(s.hint()?.id, 'b');
    assert.equal(s.hint(), null, 'out of hints');
    s.tap(0.75, 0.75);
    assert.equal(s.stars(), 2);
});

test('viewport: starts fitted, zoom keeps the point under the finger, pan is clamped', () => {
    const vp = new PhotoViewport(720, 960, 1536, 2048);
    assert.ok(Math.abs(vp.scale - 720 / 1536) < 1e-9);
    const before = vp.toUV(100, 200);
    vp.zoomAt(100, 200, 2);
    const after = vp.toUV(100, 200);
    assert.ok(Math.abs(before.u - after.u) < 1e-9 && Math.abs(before.v - after.v) < 1e-9);
    vp.pan(10_000, 10_000);
    const halfOverflowX = (1536 * vp.scale - 720) / 2;
    assert.ok(Math.abs(vp.x - halfOverflowX) < 1e-9, 'cannot pan past the photo edge');
    vp.zoomAt(0, 0, 0.01);
    assert.equal(vp.scale, vp.minScale);
    assert.equal(vp.x, 0);
});

test('viewport: center is (0.5, 0.5) and top-left maps to (0, 0)', () => {
    const vp = new PhotoViewport(720, 960, 1536, 2048);
    assert.deepEqual(vp.toUV(0, 0), { u: 0.5, v: 0.5 });
    const tl = vp.toUV(-360, 480);
    assert.ok(Math.abs(tl.u) < 1e-9 && Math.abs(tl.v) < 1e-9);
    assert.deepEqual(PhotoViewport.uvToLocal(0, 0, 100, 200), { x: -50, y: 100 });
});

test('progress: keeps best stars across launches', () => {
    const mem: Record<string, string> = {};
    const store = { getItem: (k: string) => mem[k] ?? null, setItem: (k: string, v: string) => { mem[k] = v; } };
    const p = new Progress(store);
    p.complete('a', 3);
    p.complete('a', 1);
    assert.equal(p.data.stars.a, 3);
    assert.equal(new Progress(store).totalStars(), 3);
    mem['timetravel.progress.v1'] = '{broken';
    assert.equal(new Progress(store).totalStars(), 0);
});

test('manifest helpers', () => {
    const m = { format: 1, eras: { '1940s': { label: { en: '1940s' }, levels: [{ id: 'a', path: 'p/a', title: { en: 'A' } }] } } };
    assert.deepEqual(playlist(m).map((l) => l.id), ['a']);
    assert.equal(text({ en: 'Hi', zh: '嗨' }, 'zh'), '嗨');
    assert.equal(text({ en: 'Hi' }, 'es'), 'Hi');
    assert.equal(text({ en: 'Hi', es: 'Hola' }, 'es'), 'Hola');
    assert.equal(text('plain', 'es'), 'plain');
});

test('gallery lists only levels with stars, in playlist order, with their index', () => {
    const lv = (id: string) => ({ id, path: `levels/1940s/${id}`, title: { en: id } });
    const got = completedLevels([lv('a'), lv('b'), lv('c')], { c: 2, a: 1, b: 0 });
    assert.deepEqual(got.map((g) => [g.level.id, g.index]), [['a', 0], ['c', 2]]);
});

test('thumbnail path sits in img/thumb next to the image', () => {
    assert.equal(thumbPath('levels/1940s/img/03-diner'), 'levels/1940s/img/thumb/03-diner');
});

test('gallery grid fills the width and grows by whole rows', () => {
    const g = gridLayout(7, 3, 720, 20, 4 / 3, 40);
    assert.equal(g.cellW, (720 - 80) / 3);
    assert.equal(g.cells.length, 7);
    assert.equal(g.cells[0].x, -360 + 20 + g.cellW / 2);
    assert.equal(g.cells[3].y, g.cells[0].y + g.rowH); // 4th cell starts row 2
    assert.equal(g.height, 20 + 3 * g.rowH);
});

test('image-local point maps to top-left normalized coords', () => {
    assert.deepEqual(localToUV(0, 0, 100, 200), { u: 0.5, v: 0.5 });
    assert.deepEqual(localToUV(-50, 100, 100, 200), { u: 0, v: 0 });
});
test('confetti: bursts fly up from the bottom, fall back and are all gone within five seconds', () => {
    let seed = 1;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    let ps = burst(60, 720, 1280, 6, rnd);
    assert.equal(ps.length, 60);
    assert.ok(ps.every((p) => p.vy > 0 && p.y < -500 && p.color >= 0 && p.color < 6));
    ps = step(ps, 0.3, 1280);
    assert.ok(ps.every((p) => p.y > -600), 'still rising after 0.3 s');
    for (let i = 0; i < 100; i++) ps = step(ps, 0.05, 1280);
    assert.equal(ps.length, 0);
    const p = burst(1, 720, 1280, 6, rnd)[0];
    assert.equal(alpha(p), 255);
    assert.equal(corners(p).length, 4);
});

test('ending: both languages tell the same story and the markup is balanced', () => {
    assert.equal(ENDING.es.sections.length, ENDING.en.sections.length);
    ENDING.en.sections.forEach((s, i) => assert.equal(ENDING.es.sections[i].lines.length, s.lines.length, s.decade));
    for (const lang of ['en', 'es', 'xx']) {
        const rt = endingRichText(lang);
        for (const tag of ['b', 'size', 'color']) {
            const open = (rt.match(new RegExp(`<${tag}[=>]`, 'g')) ?? []).length;
            assert.equal(open, (rt.match(new RegExp(`</${tag}>`, 'g')) ?? []).length, `${lang} <${tag}>`);
        }
    }
    assert.deepEqual(ENDING.en.sections.map((s) => s.decade), ['1940s', '1960s', '1980s', '2000s', '2020s']);
    assert.ok(endingRichText('en').includes('Our love doesn\'t.') && endingRichText('en').includes('The End'));
    assert.ok(endingRichText('en').includes('<size=36>Thank you for playing.</size>'));
    assert.ok(endingRichText('en').endsWith('<size=26>Developed and published by INTELLISPEECH INC</size>'));
    assert.ok(endingRichText('es').endsWith('<size=26>Desarrollado y publicado por INTELLISPEECH INC</size>'));
    assert.ok(endingRichText('es').includes('Nuestro amor, no.'));
});