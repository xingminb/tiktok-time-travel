/**
 * The closing scroll shown after the last level: from the 1940s to today in steps of twenty
 * years, one big change per decade, ending on what never changed and a thank-you.
 */

export interface EndingSection {
    decade: string;
    lines: string[];
}

export interface Ending {
    intro: string[];
    sections: EndingSection[];
    outro: string[];
    end: string;
    thanks: string;
    /** Developer and publisher credit, the very last line. */
    credit: string;
}

export const ENDING: Record<string, Ending> = {
    en: {
        intro: [
            'You found every one.',
            'Every phone, every robot, every thing that didn\'t belong.',
            'Now let\'s walk back home, the long way.',
        ],
        sections: [
            { decade: '1940s', lines: [
                'An electric refrigerator hums in most American kitchens.',
                'The milk stays cold. Sunday\'s leftovers become Monday\'s lunch.',
            ] },
            { decade: '1960s', lines: [
                'People walk on the Moon.',
                'That same year, one computer sends another its very first message.',
            ] },
            { decade: '1980s', lines: [
                'Computers leave the laboratories and move into our homes.',
                'By the end of the decade, someone dreams up the World Wide Web.',
            ] },
            { decade: '2000s', lines: [
                'The phone, the camera, the map and the music',
                'all fit into one pocket.',
            ] },
            { decade: '2020s', lines: [
                'We build artificial intelligence:',
                'machines that read, write, draw and talk with us.',
                'AI is changing the way the whole world works, learns and lives.',
            ] },
        ],
        outro: [
            'The machines changed.',
            'The kitchen got smarter, the phone got smaller, the world got closer.',
            '',
            'But look again at the photographs.',
            'A mother sets a warm pie on the counter.',
            'A couple cuts their wedding cake while their friends cheer.',
            'A whole ballpark jumps to its feet as the ball flies over the fence.',
            'Two skaters hold hands so neither one falls.',
            '',
            'That part never needed inventing.',
            '',
            'Times change.',
            'Our love doesn\'t.',
        ],
        end: 'The End',
        thanks: 'Thank you for playing.',
        credit: 'Developed and published by INTELLISPEECH INC',
    },
    es: {
        intro: [
            'Los encontraste todos.',
            'Cada teléfono, cada robot, cada cosa fuera de su época.',
            'Ahora volvamos a casa, por el camino largo.',
        ],
        sections: [
            { decade: 'Años 40', lines: [
                'Un refrigerador eléctrico zumba en la mayoría de las cocinas de Estados Unidos.',
                'La leche se mantiene fría. Las sobras del domingo son el almuerzo del lunes.',
            ] },
            { decade: 'Años 60', lines: [
                'El ser humano camina sobre la Luna.',
                'Ese mismo año, una computadora envía a otra su primer mensaje.',
            ] },
            { decade: 'Años 80', lines: [
                'Las computadoras salen de los laboratorios y entran en nuestros hogares.',
                'Al final de la década, alguien imagina la World Wide Web.',
            ] },
            { decade: 'Años 2000', lines: [
                'El teléfono, la cámara, el mapa y la música',
                'caben en un solo bolsillo.',
            ] },
            { decade: 'Años 2020', lines: [
                'Creamos la inteligencia artificial:',
                'máquinas que leen, escriben, dibujan y conversan con nosotros.',
                'La IA está cambiando cómo el mundo entero trabaja, aprende y vive.',
            ] },
        ],
        outro: [
            'Las máquinas cambiaron.',
            'La cocina se volvió más lista, el teléfono más pequeño, el mundo más cercano.',
            '',
            'Pero mira otra vez las fotografías.',
            'Una madre deja un pastel caliente sobre la encimera.',
            'Una pareja corta su pastel de bodas mientras sus amigos aplauden.',
            'Todo un estadio se pone de pie cuando la pelota vuela sobre la cerca.',
            'Dos patinadores se toman de la mano para que ninguno caiga.',
            '',
            'Eso nunca hubo que inventarlo.',
            '',
            'Los tiempos cambian.',
            'Nuestro amor, no.',
        ],
        end: 'Fin',
        thanks: 'Gracias por jugar.',
        credit: 'Desarrollado y publicado por INTELLISPEECH INC',
    },
};

/** The ending as Cocos RichText markup: decades large and in the accent colour, the closing line bold. */
export function endingRichText(lang: string, accent = '#f59e0b'): string {
    const e = ENDING[lang] ?? ENDING.en;
    const esc = (s: string) => s.replace(/</g, '‹').replace(/>/g, '›');
    const para = (lines: string[]) => lines.map(esc).join('\n');
    const parts = [para(e.intro)];
    for (const s of e.sections) {
        // RichText uses one fixed line height, so the big decade gets an empty line below it
        parts.push(`<size=56><b><color=${accent}>${esc(s.decade)}</color></b></size>\n\n${para(s.lines)}`);
    }
    const outro = e.outro.map(esc);
    const last = outro.length - 1;
    outro[last] = `\n<size=48><b>${outro[last]}</b></size>`;
    parts.push(outro.join('\n'));
    parts.push(`\n<size=64><b><color=${accent}>${esc(e.end)}</color></b></size>\n\n\n<size=36>${esc(e.thanks)}</size>\n\n<size=26>${esc(e.credit)}</size>`);
    return parts.join('\n\n\n');
}
