// As pessoas da página, todas feitas de um traço só: a linha corre no chão, sobe, contorna alguém
// e volta para o chão, como o traço de um eletrocardiograma. Aqui só há desenho, nenhum número.
import { svg } from "./comum.js";

// Cada figura: altura em pixels e meia largura dos ombros e do quadril, em centésimos da altura.
const FIGURAS = [
  { altura: 76, ombro: 13, quadril: 9, cabelo: "curto", roupa: "calca" },
  { altura: 71, ombro: 11.6, quadril: 8.8, cabelo: "longo", roupa: "saia" },
  { altura: 79, ombro: 14, quadril: 9.8, cabelo: "curto", roupa: "calca" },
  { altura: 67, ombro: 12, quadril: 9.6, cabelo: "coque", roupa: "saia" },
  { altura: 74, ombro: 12.2, quadril: 8.8, cabelo: "crespo", roupa: "calca" },
  { altura: 68, ombro: 12.8, quadril: 9.8, cabelo: "curto", roupa: "calca", bengala: true },
  { altura: 72, ombro: 13, quadril: 10.4, cabelo: "chanel", roupa: "calca" },
  { altura: 74, ombro: 12, quadril: 8.8, cabelo: "longo", roupa: "calca" },
];
export const ALTURA = 82;

const n = (v) => Math.round(v * 100) / 100;

// Cabeça e cabelo, do pescoço ao alto. A altura inteira da pessoa vale 100.
const CABECAS = {
  curto: [["L", 2.5, 86.3], ["C", 4.4, 87.2, 5.5, 89.6, 5.6, 92.4], ["C", 5.9, 97.2, 3.6, 100, 0, 100]],
  longo: [["C", 5.8, 82.3, 7.5, 83.4, 6.9, 88], ["C", 7.3, 97, 4.8, 100.8, 0, 100.8]],
  chanel: [["L", 2.5, 85.8], ["C", 4.6, 85, 7.2, 85.4, 7, 90], ["C", 7.1, 97.5, 4.2, 100.8, 0, 100.8]],
  coque: [["L", 2.5, 86.3], ["C", 4.4, 87.2, 5.5, 89.6, 5.6, 92.4], ["C", 5.9, 96.6, 4.4, 99.2, 2.2, 100], ["C", 4.2, 101.2, 3.6, 105, 0, 105]],
  crespo: [["L", 2.5, 86.3], ["C", 8.6, 86.2, 10.2, 102.6, 0, 102.6]],
};

// Meio contorno, do pé ao alto da cabeça. O outro lado é o espelho.
function lado({ ombro: o, quadril: q, cabelo, roupa }) {
  const pernas = roupa === "saia"
    ? [["L", 6.8, 0], ["C", 6.8, 2.2, 5.4, 3, 5.2, 5], ["C", 5.8, 12, 6.6, 17, 6.2, 25], ["L", q + 1.6, 24.4], ["C", q + 1.6, 36, q + 0.8, 45, q - 0.2, 52]]
    : [["L", 7.8, 0], ["C", 7.8, 2, 7, 3, 6.9, 4.6], ["C", 7.6, 20, q - 0.8, 36, q, 50]];
  const braco = [
    ["L", o - 2.6, 46], ["C", o - 2.2, 42.4, o + 1, 42.4, o + 1.1, 46.6],
    ["C", o + 1.9, 56, o + 1.4, 66, o + 0.2, 74], ["C", o - 0.6, 79.6, o - 4, 81.4, 3.2, 83.2],
  ];
  return [...pernas, ...braco, ...CABECAS[cabelo]];
}

// Junta o lado esquerdo (subindo) com o direito (o mesmo caminho, de volta).
function contorno(figura, cx, chao, escala) {
  const passos = lado(figura);
  const e = (escala * figura.altura) / 100;
  const p = (x, y, s) => `${n(cx + s * x * e)} ${n(chao - y * e)}`;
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
  return d;
}

// Caminho, em centésimos da altura, para as partes internas da figura.
function caminho(figura, cx, chao, escala, passos) {
  const e = (escala * figura.altura) / 100;
  return passos.map(([tipo, ...c]) => {
    const pontos = [];
    for (let i = 0; i < c.length; i += 2) pontos.push(`${n(cx + c[i] * e)} ${n(chao - c[i + 1] * e)}`);
    return tipo + pontos.join(",");
  }).join("");
}
const VAO = {
  calca: [["M", -2.8, 0], ["C", -2.8, 3, -1.8, 30, 0, 45], ["C", 1.8, 30, 2.8, 3, 2.8, 0]],
  saia: [["M", -2.4, 0], ["C", -2.6, 5, -1.3, 14, -1.2, 24.4], ["L", 1.2, 24.4], ["C", 1.3, 14, 2.6, 5, 2.4, 0]],
};

export function figuraDe({ age, sex }) {
  const branco = age >= 65; // cabelo só no contorno
  if (sex === 1) return { ...FIGURAS[age >= 78 ? 5 : age < 30 ? 4 : 2], branco };
  if (age >= 78) return { ...FIGURAS[3], altura: 66, branco, bengala: true };
  if (age >= 65) return { ...FIGURAS[6], altura: 70, roupa: "saia", branco };
  return FIGURAS[age < 40 ? 1 : 7];
}

// De perto, a pessoa ganha braços, gola, barra da roupa e cabelo.
function detalhes(g, figura, cx, chao, escala) {
  const { ombro: o, quadril: q, cabelo, roupa } = figura;
  const risco = (passos, classe = "detalhe") => svg(g, "path", { class: classe, d: caminho(figura, cx, chao, escala, passos) });
  for (const s of [-1, 1]) risco([["M", s * (o - 3), 70], ["C", s * (o - 3.4), 62, s * (o - 3), 54, s * (o - 2.6), 47]]);
  risco([["M", -3.4, 83], ["C", -2.2, 80.4, 2.2, 80.4, 3.4, 83]]);
  if (roupa === "calca") risco([["M", -q, 50], ["C", -3, 49, 3, 49, q, 50]]);
  else risco([["M", -q + 1, 58], ["C", -3, 57.2, 3, 57.2, q - 1, 58]]);
  // o cabelo usa o próprio contorno da cabeça, então nunca passa dela
  const lados = CABECAS[cabelo].slice({ longo: 0, chanel: 1, crespo: 1, curto: 2, coque: 2 }[cabelo]);
  const comeco = { curto: [5.6, 92.4], coque: [5.6, 92.4], longo: [3.2, 83.2], chanel: [2.5, 85.8], crespo: [2.5, 86.3] }[cabelo];
  const cantos = [comeco, ...lados.map((c) => c.slice(-2))];
  const volta = lados.map((c, k) => ["C", -c[3], c[4], -c[1], c[2], -cantos[k][0], cantos[k][1]]).reverse();
  const rosto = cabelo === "curto" || cabelo === "coque"
    ? [["C", -4.6, 95.4, -2, 96.6, 0.6, 96.4], ["C", 3, 96.2, 4.8, 95, ...comeco]]
    : [["C", -4.6, 87.6, -5.2, 90, -5, 92.6], ["C", -4, 95.6, -1.6, 96.8, 0.8, 96.4], ["C", 3.2, 96, 4.6, 94.8, 5, 92.6], ["C", 5.2, 90, 4.6, 87.6, ...comeco]];
  risco([["M", ...comeco], ...lados, ...volta, ...rosto], figura.branco ? "cabelo branco" : "cabelo");
}

// Uma pessoa sozinha, com o corpo preenchido e o contorno à parte.
export function pessoa(pai, figura, cx, chao, escala, classe = "") {
  const g = svg(pai, "g", { class: `pessoa ${classe}` });
  const forma = `M${contorno(figura, cx, chao, escala).slice(1)}`;
  const vao = caminho(figura, cx, chao, escala, VAO[figura.roupa]);
  svg(g, "path", { class: "corpo", "fill-rule": "evenodd", d: `${forma}Z${vao}Z` });
  const o = figura.ombro;
  const bengala = figura.bengala ? caminho(figura, cx, chao, escala, [["M", o - 1, 47.5], ["C", o + 1, 49.6, o + 3, 49, o + 3, 46.5], ["L", o + 3.4, 0]]) : "";
  svg(g, "path", { class: "contorno", d: `${forma}${vao}${bengala}` });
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
  raiz.setAttribute("preserveAspectRatio", "xMinYMid meet");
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
      linha += contorno(figura, cx, chao, 1);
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
