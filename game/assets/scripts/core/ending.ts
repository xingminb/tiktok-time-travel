/**
 * The closing scroll shown after the last level: a short walk from the 1940s to today, ending on
 * what never changed. Each section is a year (or decade) and a few lines; `outro` closes it.
 */

export interface EndingSection {
    year: string;
    lines: string[];
}

export interface Ending {
    intro: string[];
    sections: EndingSection[];
    outro: string[];
    end: string;
}

export const ENDING: Record<string, Ending> = {
    en: {
        intro: [
            'You found every one.',
            'Every phone, every robot, every thing that didn\'t belong.',
            'Now let\'s walk back home, the long way.',
        ],
        sections: [
            { year: '1940s', lines: [
                'An electric refrigerator hums in most American kitchens.',
                'The milk stays cold. Sunday\'s leftovers become Monday\'s lunch.',
            ] },
            { year: '1945', lines: [
                'A chocolate bar melts in Percy Spencer\'s pocket, next to a radar tube.',
                'Twenty-two years later, the microwave oven moves into our kitchens.',
            ] },
            { year: '1947', lines: [
                'At Bell Labs, a tiny switch called the transistor is born.',
                'Every screen you tapped today grew from it.',
            ] },
            { year: '1950s', lines: [
                'Families pull their chairs around a new glowing box.',
                'By 1960, nearly nine homes in ten have a television.',
            ] },
            { year: '1969', lines: [
                'People walk on the Moon.',
                'That same autumn, one computer sends another its first message: "LO".',
                'It meant to say LOGIN. It crashed after two letters. It was a start.',
            ] },
            { year: '1973', lines: [
                'On a New York sidewalk, Martin Cooper makes the first call',
                'on a handheld mobile phone.',
            ] },
            { year: '1989', lines: [
                'Tim Berners-Lee proposes a web of linked pages.',
                'The world begins to fit inside a window.',
            ] },
            { year: '1994', lines: [
                'The QR code is invented to keep track of car parts.',
                'One day it will be the menu at your favourite diner.',
            ] },
            { year: '2007', lines: [
                'The phone, the camera, the map and the music',
                'all fit into one pocket.',
            ] },
            { year: '2010s', lines: [
                'Air fryers. Smart fridges. Selfie sticks. Robots that bring the soup.',
                'And somewhere, a grandmother still bakes her pie in the oven.',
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
    },
    es: {
        intro: [
            'Los encontraste todos.',
            'Cada teléfono, cada robot, cada cosa fuera de su época.',
            'Ahora volvamos a casa, por el camino largo.',
        ],
        sections: [
            { year: 'Años 40', lines: [
                'Un refrigerador eléctrico zumba en la mayoría de las cocinas de Estados Unidos.',
                'La leche se mantiene fría. Las sobras del domingo son el almuerzo del lunes.',
            ] },
            { year: '1945', lines: [
                'Una barra de chocolate se derrite en el bolsillo de Percy Spencer, junto a un tubo de radar.',
                'Veintidós años después, el microondas llega a nuestras cocinas.',
            ] },
            { year: '1947', lines: [
                'En los Laboratorios Bell nace un interruptor diminuto: el transistor.',
                'Cada pantalla que tocaste hoy creció a partir de él.',
            ] },
            { year: 'Años 50', lines: [
                'Las familias acercan sus sillas a una nueva caja luminosa.',
                'En 1960, casi nueve de cada diez hogares tienen televisor.',
            ] },
            { year: '1969', lines: [
                'El ser humano camina sobre la Luna.',
                'Ese mismo otoño, una computadora envía a otra su primer mensaje: "LO".',
                'Quería decir LOGIN. Se colgó tras dos letras. Fue un comienzo.',
            ] },
            { year: '1973', lines: [
                'En una acera de Nueva York, Martin Cooper hace la primera llamada',
                'desde un teléfono móvil de mano.',
            ] },
            { year: '1989', lines: [
                'Tim Berners-Lee propone una red de páginas enlazadas.',
                'El mundo empieza a caber en una ventana.',
            ] },
            { year: '1994', lines: [
                'Se inventa el código QR para seguir piezas de automóviles.',
                'Un día será la carta de tu cafetería favorita.',
            ] },
            { year: '2007', lines: [
                'El teléfono, la cámara, el mapa y la música',
                'caben en un solo bolsillo.',
            ] },
            { year: 'Años 2010', lines: [
                'Freidoras de aire. Refrigeradores inteligentes. Palos de selfi. Robots que traen la sopa.',
                'Y en algún lugar, una abuela sigue horneando su pastel en el horno.',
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
    },
};

/** The ending as Cocos RichText markup: years large and in the accent colour, the closing line bold. */
export function endingRichText(lang: string, accent = '#f59e0b'): string {
    const e = ENDING[lang] ?? ENDING.en;
    const esc = (s: string) => s.replace(/</g, '‹').replace(/>/g, '›');
    const para = (lines: string[]) => lines.map(esc).join('\n');
    const parts = [para(e.intro)];
    for (const s of e.sections) {
        // RichText uses one fixed line height, so the big year gets an empty line below it
        parts.push(`<size=56><b><color=${accent}>${esc(s.year)}</color></b></size>\n\n${para(s.lines)}`);
    }
    const outro = e.outro.map(esc);
    const last = outro.length - 1;
    outro[last] = `\n<size=48><b>${outro[last]}</b></size>`;
    parts.push(outro.join('\n'));
    parts.push(`\n<size=64><b><color=${accent}>${esc(e.end)}</color></b></size>`);
    return parts.join('\n\n\n');
}
