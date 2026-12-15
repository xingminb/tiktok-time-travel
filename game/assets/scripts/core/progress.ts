/** Saved progress: best stars per level and settings. Every launch starts at level 1. Storage is injected for tests. */
export interface KeyValueStore {
    getItem(key: string): string | null;
    setItem(key: string, value: string): void;
}

export interface ProgressData {
    stars: { [levelId: string]: number };
    lang: string | null;
    /** Background music on/off; null = never chosen (on). */
    music: boolean | null;
}

const KEY = 'timetravel.progress.v1';

export class Progress {
    data: ProgressData;
    private readonly store: KeyValueStore;

    constructor(store: KeyValueStore) {
        this.store = store;
        this.data = { stars: {}, lang: null, music: null };
        try {
            const raw = store.getItem(KEY);
            if (raw) this.data = { ...this.data, ...JSON.parse(raw) };
        } catch {
            // corrupted save: start fresh
        }
    }

    save(): void {
        this.store.setItem(KEY, JSON.stringify(this.data));
    }

    /** Record a result, keeping the best star count. */
    complete(levelId: string, stars: number): void {
        this.data.stars[levelId] = Math.max(stars, this.data.stars[levelId] ?? 0);
        this.save();
    }

    totalStars(): number {
        return Object.values(this.data.stars).reduce((a, b) => a + b, 0);
    }
}
