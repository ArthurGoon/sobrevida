// As pessoas da página, todas feitas de um traço só: a linha corre no chão, sobe, contorna alguém
// e volta para o chão, como o traço de um eletrocardiograma. Aqui só há desenho, nenhum número.
import { svg } from "./comum.js";

// Medidas de cada figura, com os pés em (0, 0) e a cabeça para cima.
const FIGURAS = [
  { altura: 74, ombro: 10.5, quadril: 7.5, cabelo: "curto", roupa: "calca" },
  { altura: 68, ombro: 9, quadril: 8.5, cabelo: "longo", roupa: "saia" },
  { altura: 76, ombro: 12, quadril: 9.5, cabelo: "curto", roupa: "calca" },
  { altura: 64, ombro: 9.5, quadril: 9.5, cabelo: "coque", roupa: "saia" },
  { altura: 70, ombro: 9, quadril: 8, cabelo: "crespo", roupa: "calca" },
  { altura: 63, ombro: 10, quadril: 9, cabelo: "curto", roupa: "calca", bengala: true },
  { altura: 70, ombro: 11.5, quadril: 11, cabelo: "longo", roupa: "calca" },
  { altura: 72, ombro: 10, quadril: 8, cabelo: "coque", roupa: "calca" },
];
export const ALTURA = 82;

const n = (v) => Math.round(v * 100) / 100;

// Meio contorno, do pé ao alto da cabeça. O outro lado é o espelho.
function lado({ altura: a, ombro: o, quadril: q, cabelo, roupa }) {
  const cabeca = 6.1;
  const topo = a - 2 * cabeca;
  const corpo = roupa === "saia"
    ? [["L", 4.6, 0], ["L", 4.4, a * 0.2], ["L", q + 3.4, a * 0.22], ["C", q + 2.4, a * 0.34, q - 1.2, a * 0.42, q - 0.8, a * 0.47]]
    : [["L", q - 1, 0], ["C", q - 0.6, a * 0.18, q, a * 0.3, q, a * 0.42]];
  const braco = [
    ["L", o + 0.6, a * 0.41], ["C", o + 2.6, a * 0.41, o + 2.8, a * 0.46, o + 2.4, a * 0.5],
    ["L", o + 0.9, a * 0.69], ["C", o + 0.4, a * 0.76, o - 2.4, a * 0.78, 3, a * 0.795],
  ];
  const rosto = {
    curto: [["L", 2.7, topo + 0.8], ["C", cabeca + 0.9, topo + 1.6, cabeca + 1.6, a, 0, a]],
    longo: [["C", 6, a * 0.77, 8.6, a * 0.76, 8.2, topo + 3], ["C", 8.4, a - 1, 5, a + 0.8, 0, a + 0.8]],
    coque: [["L", 2.7, topo + 0.8], ["C", cabeca + 0.9, topo + 1.6, cabeca + 1.4, a - 0.6, 3, a - 0.2], ["C", 4.6, a + 1.4, 3.6, a + 5, 0, a + 5]],
    crespo: [["L", 2.7, topo + 0.6], ["C", 10, topo + 0.4, 11, a + 2.4, 0, a + 2.6]],
  }[cabelo];
  return [...corpo, ...braco, ...rosto];
}

// Junta o lado esquerdo (subindo) com o direito (o mesmo caminho, de volta).
function contorno(figura, cx, chao, escala) {
  const passos = lado(figura);
  const p = (x, y, s) => `${n(cx + s * x * escala)} ${n(chao - y * escala)}`;
  let d = "";
  for (const [tipo, ...c] of passos) {
    d += tipo;
    for (let i = 0; i < c.length; i += 2) d += `${i ? "," : ""}${p(c[i], c[i + 1], -1)}`;
  }
  const pontos = passos.map((c) => c.slice(-2));
  for (let i = passos.length - 1; i > 0; i--) {
    const [tipo, ...c] = passos[i];
    const fim = p(...pontos[i - 1], 1);
    d += tipo === "L" ? `L${fim}` : `C${p(c[2], c[3], 1)},${p(c[0], c[1], 1)},${fim}`;
  }
  if (figura.bengala) {
    const mao = figura.ombro + 2;
    d += `M${p(mao, figura.altura * 0.45, 1)}L${p(mao + 1.6, 0, 1)}`;
  }
  return d;
}

const vinco = ({ altura, roupa }, cx, chao, e) =>
  roupa === "calca" ? `M${n(cx - 1.1 * e)} ${n(chao)}L${n(cx)} ${n(chao - altura * 0.38 * e)}L${n(cx + 1.1 * e)} ${n(chao)}Z` : "";

export function figuraDe({ age, sex }) {
  if (age >= 78) return { ...FIGURAS[sex === 1 ? 5 : 3], bengala: true };
  if (sex === 1) return age < 30 ? FIGURAS[4] : FIGURAS[2];
  return age < 40 ? FIGURAS[1] : age < 62 ? FIGURAS[6] : FIGURAS[3];
}

// De perto, a pessoa ganha braços, gola, barra da roupa e cabelo.
function detalhes(g, { altura: a, ombro: o, quadril: q, cabelo, roupa }, cx, chao, e) {
  const p = (x, y) => `${n(cx + x * e)} ${n(chao - y * e)}`;
  const topo = a - 12.2;
  const risco = (d) => svg(g, "path", { class: "detalhe", d });
  for (const s of [-1, 1]) risco(`M${p(s * (o - 1.8), a * 0.67)}C${p(s * (o - 2.2), a * 0.58)},${p(s * (o - 1.6), a * 0.5)},${p(s * (o - 0.2), a * 0.43)}`);
  risco(`M${p(-3.6, a * 0.79)}C${p(-2.4, a * 0.755)},${p(2.4, a * 0.755)},${p(3.6, a * 0.79)}`);
  if (roupa === "calca") risco(`M${p(-q + 0.4, a * 0.45)}C${p(-2, a * 0.435)},${p(2, a * 0.435)},${p(q - 0.4, a * 0.45)}`);
  else risco(`M${p(-q + 0.6, a * 0.5)}L${p(q - 0.6, a * 0.5)}`);
  const franja = { curto: [6.6, 7.4], longo: [5.4, 6.6], coque: [6.2, 7.2], crespo: [6.4, 6.2] }[cabelo];
  const [largo, alto] = franja;
  risco(`M${p(-largo, topo + alto)}C${p(-largo * 0.4, topo + alto + 3.4)},${p(largo * 0.5, topo + alto + 2.8)},${p(largo, topo + alto)}`);
  if (cabelo === "longo" || cabelo === "crespo") for (const s of [-1, 1]) risco(`M${p(s * 5.2, topo + alto)}C${p(s * 5.4, topo + 2.6)},${p(s * 4.2, topo + 0.8)},${p(s * 2.7, topo - 0.6)}`);
}

// Uma pessoa sozinha, com o corpo preenchido e o contorno à parte.
export function pessoa(pai, figura, cx, chao, escala, classe = "") {
  const g = svg(pai, "g", { class: `pessoa ${classe}` });
  const forma = contorno(figura, cx, chao, escala).slice(1);
  svg(g, "path", { class: "corpo", "fill-rule": "evenodd", d: `M${forma.split("M")[0]}Z${vinco(figura, cx, chao, escala)}` });
  svg(g, "path", { class: "contorno", d: `M${forma}` });
  if (escala > 2) detalhes(g, figura, cx, chao, escala);
  return g;
}

// Ordem espalhada: cada pessoa nova fica longe das já escolhidas. Assim o sorteio não forma manchas
// e mudar de 18 para 24 mantém as mesmas 18.
export function ordemEspalhada(total, colunas) {
  const fator = 2.2; // as fileiras são mais altas que largas
  const onde = Array.from({ length: total }, (_, i) => [i % colunas, Math.floor(i / colunas) * fator]);
  let semente = 28;
  const acaso = () => ((semente = (semente * 16807) % 2147483647) / 2147483647);
  const livres = new Set(onde.keys());
  const ordem = [];
  while (livres.size) {
    const tenta = [...livres].sort(() => acaso() - 0.5).slice(0, 12);
    const recentes = ordem.slice(-24);
    const perto = (i) => Math.min(99, ...recentes.map((j) => Math.hypot(onde[i][0] - onde[j][0], onde[i][1] - onde[j][1])));
    const escolhida = tenta.reduce((a, b) => (perto(b) > perto(a) ? b : a));
    livres.delete(escolhida);
    ordem.push(escolhida);
  }
  return ordem;
}

// As 100 pessoas em fileiras, com a linha contínua por baixo de cada fileira.
export function multidao(raiz, colunas = 20, total = 100) {
  const [celula, fileira] = [34, ALTURA + 8];
  const linhas = total / colunas;
  raiz.setAttribute("viewBox", `0 0 ${colunas * celula} ${linhas * fileira}`);
  const pessoas = [];
  for (let l = 0; l < linhas; l++) {
    const chao = (l + 1) * fileira - 2;
    let linha = `M0 ${chao}`;
    const g = svg(raiz, "g");
    const traco = svg(raiz, "path", { class: "traco", pathLength: 1 });
    traco.style.setProperty("--l", l);
    for (let c = 0; c < colunas; c++) {
      const i = l * colunas + c;
      const figura = FIGURAS[(i * 5 + l * 3 + (i % 3)) % FIGURAS.length];
      const cx = (c + 0.5) * celula;
      linha += contorno({ ...figura, bengala: false }, cx, chao, 1);
      const p = pessoa(g, figura, cx, chao, 1);
      p.style.setProperty("--c", c / colunas);
      p.style.setProperty("--l", l);
      p.dataset.tom = (i * 7) % 3;
      pessoas.push(p);
    }
    traco.setAttribute("d", `${linha}L${colunas * celula} ${chao}`);
  }
  return pessoas;
}
