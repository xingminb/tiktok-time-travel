import { LevelObject } from './types';

export interface HitOptions {
    /** Extra forgiveness around every box, as a fraction of the image WIDTH. */
    padding: number;
    /** Tap targets are at least this wide/tall, as a fraction of the image WIDTH. */
    minSize: number;
}

export const DEFAULT_HIT: HitOptions = { padding: 0.015, minSize: 0.07 };

/**
 * The tap target of an object in normalized image coords (top-left origin): its box grown by
 * `padding` and to at least `minSize`, measured in image-width units so a small object is as
 * easy to hit horizontally as vertically. `aspect` = image width / height.
 */
export function tapTarget(o: LevelObject, aspect: number, opt: HitOptions = DEFAULT_HIT) {
    const [x, y, w, h] = o.box;
    const cx = x + w / 2;
    const cy = y + h / 2;
    const halfW = Math.max(w / 2 + opt.padding, opt.minSize / 2);
    const halfH = Math.max(h / 2 + opt.padding * aspect, (opt.minSize * aspect) / 2);
    return { x0: cx - halfW, y0: cy - halfH, x1: cx + halfW, y1: cy + halfH, area: 4 * halfW * halfH };
}

/**
 * Which object a tap at (u, v) hits. When targets overlap, the smallest one wins (a phone held
 * in front of a large billboard should still be hittable).
 */
export function hitObject(
    objects: LevelObject[], u: number, v: number, aspect: number, opt: HitOptions = DEFAULT_HIT,
): LevelObject | null {
    let best: LevelObject | null = null;
    let bestArea = Infinity;
    for (const o of objects) {
        const t = tapTarget(o, aspect, opt);
        if (u >= t.x0 && u <= t.x1 && v >= t.y0 && v <= t.y1 && t.area < bestArea) {
            best = o;
            bestArea = t.area;
        }
    }
    return best;
}
