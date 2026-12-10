import { ManifestLevel } from './types';

/** Completed levels (at least one star) in playlist order, with their index in the playlist. */
export function completedLevels(levels: ManifestLevel[], stars: { [id: string]: number }) {
    return levels.map((level, index) => ({ level, index })).filter(({ level }) => (stars[level.id] ?? 0) > 0);
}

/** resources path of a level's thumbnail: <dir>/img/thumb/<id> next to <dir>/img/<id>. */
export function thumbPath(imageSrc: string): string {
    const i = imageSrc.lastIndexOf('/');
    return `${imageSrc.slice(0, i)}/thumb/${imageSrc.slice(i + 1)}`;
}

/**
 * Grid of `count` cells, `cols` wide, filling `width` with `gap` between and around cells.
 * Cell centres are relative to the grid's top-centre, y growing downwards (negate for Cocos).
 */
export function gridLayout(count: number, cols: number, width: number, gap: number, cellAspect: number,
    labelH: number) {
    const cellW = (width - gap * (cols + 1)) / cols;
    const cellH = cellW * cellAspect;
    const rowH = cellH + labelH + gap;
    const cells = Array.from({ length: count }, (_, i) => {
        const col = i % cols;
        const row = Math.floor(i / cols);
        return {
            x: -width / 2 + gap + cellW / 2 + col * (cellW + gap),
            y: gap + cellH / 2 + row * rowH,
        };
    });
    return { cellW, cellH, rowH, height: gap + Math.ceil(count / cols) * rowH, cells };
}

/** Image-local point (origin at the centre, y up) -> normalized (u, v) with the origin top-left. */
export function localToUV(x: number, y: number, imgW: number, imgH: number) {
    return { u: x / imgW + 0.5, v: 0.5 - y / imgH };
}
