// Level data as written by the pipeline (`python -m ttt export --cocos ...`).
// Boxes are [x, y, w, h], normalized 0-1, origin at the image's TOP-LEFT.

export type LocalizedText = { [lang: string]: string };

export interface LevelObject {
    id: string;
    name: LocalizedText;
    fact: LocalizedText | string;
    since: number;
    box: [number, number, number, number];
}

export interface Level {
    format: number;
    id: string;
    era: string;
    year: number;
    title: LocalizedText;
    /** src: resources path without extension, e.g. "levels/1940s/img/01-street-corner". */
    image: { src: string; width: number; height: number };
    objects: LevelObject[];
    traps: LevelObject[];
}

export interface ManifestLevel {
    id: string;
    /** resources path of the level JSON, without extension. */
    path: string;
    title: LocalizedText;
}

export interface Manifest {
    format: number;
    eras: { [era: string]: { label: LocalizedText; levels: ManifestLevel[] } };
}

export function text(t: LocalizedText | string | undefined, lang: string): string {
    if (!t) return '';
    if (typeof t === 'string') return t;
    return t[lang] ?? t.en ?? Object.values(t)[0] ?? '';
}

/** Flatten every era in manifest order into one playlist. */
export function playlist(m: Manifest): ManifestLevel[] {
    const out: ManifestLevel[] = [];
    for (const era of Object.keys(m.eras)) out.push(...m.eras[era].levels);
    return out;
}
