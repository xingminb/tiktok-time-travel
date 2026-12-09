import { hitObject, HitOptions, DEFAULT_HIT } from './hitTest';
import { Level, LevelObject } from './types';

export type Status = 'playing' | 'won' | 'lost';

export type TapResult =
    | { kind: 'found'; object: LevelObject }
    | { kind: 'already'; object: LevelObject }
    | { kind: 'trap'; object: LevelObject }
    | { kind: 'miss' }
    | { kind: 'ignored' };

export interface SessionOptions {
    hearts: number;
    hints: number;
    hit: HitOptions;
}

export const DEFAULT_SESSION: SessionOptions = { hearts: 3, hints: 3, hit: DEFAULT_HIT };

/** Rules of one level: taps, hearts, hints, win/lose and stars. No engine code. */
export class GameSession {
    readonly level: Level;
    readonly opts: SessionOptions;
    readonly found = new Set<string>();
    hearts: number;
    hintsLeft: number;
    misses = 0;
    hintsUsed = 0;
    status: Status = 'playing';
    private readonly aspect: number;

    constructor(level: Level, opts: Partial<SessionOptions> = {}) {
        this.level = level;
        this.opts = { ...DEFAULT_SESSION, ...opts };
        this.hearts = this.opts.hearts;
        this.hintsLeft = this.opts.hints;
        this.aspect = level.image.width / level.image.height;
    }

    get total(): number {
        return this.level.objects.length;
    }

    /** u, v: normalized image coords, top-left origin. */
    tap(u: number, v: number): TapResult {
        if (this.status !== 'playing') return { kind: 'ignored' };
        if (u < 0 || u > 1 || v < 0 || v > 1) return { kind: 'ignored' };
        // Hit-test real objects and traps together, so the smallest target under the finger wins.
        const all = [...this.level.objects, ...this.level.traps];
        const hit = hitObject(all, u, v, this.aspect, this.opts.hit);
        if (hit && this.level.objects.includes(hit)) {
            if (this.found.has(hit.id)) return { kind: 'already', object: hit };
            this.found.add(hit.id);
            if (this.found.size === this.total) this.status = 'won';
            return { kind: 'found', object: hit };
        }
        this.misses++;
        this.hearts--;
        if (this.hearts <= 0) {
            this.hearts = 0;
            this.status = 'lost';
        }
        return hit ? { kind: 'trap', object: hit } : { kind: 'miss' };
    }

    /** Next object to hint at (first not yet found), consuming a hint; null when none left. */
    hint(): LevelObject | null {
        if (this.status !== 'playing' || this.hintsLeft <= 0) return null;
        const next = this.level.objects.find((o) => !this.found.has(o.id));
        if (!next) return null;
        this.hintsLeft--;
        this.hintsUsed++;
        return next;
    }

    /** 3 stars: no mistakes and no hints. 2: at most one mistake and one hint. Else 1. */
    stars(): number {
        if (this.status !== 'won') return 0;
        if (this.misses === 0 && this.hintsUsed === 0) return 3;
        if (this.misses <= 1 && this.hintsUsed <= 1) return 2;
        return 1;
    }
}
