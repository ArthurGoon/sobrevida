// Capítulos 4 e 5: a previsão que envelhece e o ganho de cada troca.
import { $, aoEntrar, aoMudarLargura, levar, numero, parado, sinal, svg, tela } from "./comum.js";

const TOPO = 64;
const TITULOS = [
  "No período do treino, previsão e realidade andavam juntas",
  "Com dados antigos, o modelo previu mais mortes do que aconteceram",
  "Com dados recentes, a previsão volta para perto do que acontece",
];
const TEXTOS = [
  "No período em que o modelo aprendeu, o previsto e o que aconteceu andam juntos.",
  "Anos depois, com o mesmo modelo: a mortalidade caiu e ele continuou prevendo a de antes.",
  "O mesmo tipo de modelo, agora treinado com internações de 2023 e 2024 e testado em municípios que ele não viu.",
];

export function iniciarTempo(d) {
  const secao = $("tempo");
  const botoes = [...document.querySelectorAll("button[data-periodo]")];
  let atual = 0;
  let grupo = 9;
  let valores = d.periodos[0].grupos.map((g) => [...g]);
  let erro = d.periodos[0].erro;
  let parar = () => {};
  let pecas;

  function desenhar() {
    const s = $("calibracao");
    const estreita = innerWidth < 760;
    const altura = estreita ? 330 : 430;
    const largura = tela(s, altura);
    const [x0, x1, y0, y1] = [0, largura, altura - 46, 26];
    const passo = (x1 - x0) / 10;
    const x = (i) => x0 + (i + 0.5) * passo;
    const y = (v) => y0 - (v / TOPO) * (y0 - y1);
    const grade = svg(s, "g", { class: "grade" });
    for (let i = 0; i <= 20; i++) svg(grade, "line", { x1: x0 + (i * passo) / 2, x2: x0 + (i * passo) / 2, y1, y2: y0, class: i % 2 ? "" : "forte" });
    for (let v = 0; v <= TOPO; v += 2) svg(grade, "line", { x1: x0, x2: x1, y1: y(v), y2: y(v), class: v % 10 ? "" : "forte" });
    for (const v of [20, 40, 60]) svg(s, "text", { x: 5, y: y(v) + 16, class: "medida" }, v === 60 ? "60 em 100" : v);
    svg(s, "text", { x: 0, y: altura - 24 }, "menor risco");
    svg(s, "text", { x: x1, y: altura - 24, "text-anchor": "end" }, "maior risco");
    svg(s, "text", { x: x1 / 2, y: altura - 4, "text-anchor": "middle", class: "eixo" }, estreita ? "dez grupos de internados" : "dez grupos de internados, do menor ao maior risco previsto");
    const vaos = d.periodos[0].grupos.map((_, i) => svg(s, "line", { class: "vao", x1: x(i), x2: x(i) }));
    const linha = svg(s, "path", { class: "esperado" });
    const pontos = vaos.map((_, i) => svg(s, "circle", { class: "aconteceu", cx: x(i), r: estreita ? 5 : 6.5 }));
    const valoresDoGrupo = ["esperado", "aconteceu"].map((c) => svg(s, "text", { class: `valor ${c}`, "text-anchor": "middle" }));
    const alvos = vaos.map((_, i) => {
      const r = svg(s, "rect", { class: "alvo", x: x0 + i * passo, y: y1, width: passo, height: y0 - y1 });
      for (const tipo of ["pointerenter", "pointerdown"]) r.addEventListener(tipo, () => { grupo = i; atualizar(); });
      return r;
    });
    pecas = { x, y, vaos, linha, pontos, valoresDoGrupo, alvos };
    atualizar();
  }

  function atualizar() {
    const { x, y, vaos, linha, pontos, valoresDoGrupo, alvos } = pecas;
    linha.setAttribute("d", `M${valores.map(([p], i) => `${x(i).toFixed(1)} ${y(p * 100).toFixed(1)}`).join("L")}`);
    valores.forEach(([p, o], i) => {
      vaos[i].setAttribute("y1", y(p * 100));
      vaos[i].setAttribute("y2", y(o * 100));
      pontos[i].setAttribute("cy", y(o * 100));
      alvos[i].classList.toggle("ativo", i === grupo);
    });
    // o número maior fica acima do grupo e o menor, abaixo
    const doGrupo = valores[grupo];
    valoresDoGrupo.forEach((t, k) => {
      const emCima = k === 0 ? doGrupo[0] >= doGrupo[1] : doGrupo[1] > doGrupo[0];
      t.textContent = Math.round(doGrupo[k] * 100);
      t.setAttribute("x", x(grupo));
      t.setAttribute("y", y(doGrupo[k] * 100) + (emCima ? -14 : 33));
    });
    const [p, o] = d.periodos[atual].grupos[grupo];
    const [ep, eo] = [p, o].map((v) => Math.round(v * 100));
    $("grupo").textContent = `${grupo === 9 ? "No grupo de maior risco" : grupo === 0 ? "No grupo de menor risco" : `No ${grupo + 1}º grupo`}, o modelo previa ${ep} ${ep === 1 ? "morte" : "mortes"} em 100. Foram ${eo}.`;
  }

  function mudar(k) {
    parar();
    atual = k;
    botoes.forEach((b, i) => b.setAttribute("aria-pressed", i === k));
    secao.dataset.periodo = k;
    $("tempo-texto").textContent = TEXTOS[k];
    $("tempo-titulo").textContent = TITULOS[k];
    const [menor, maior] = d.erro_amostras;
    $("tempo-faixa").textContent = k === 1 ? `Este treino errou mais que os outros dez, que ficaram entre ${numero(menor * 100, 1)} e ${numero(maior * 100, 1)}.` : "";
    const de = valores.map((g) => [...g]);
    const para = d.periodos[k].grupos;
    const erroAntes = erro;
    parar = levar(0, 1, 700, (t) => {
      erro = erroAntes + (d.periodos[k].erro - erroAntes) * t;
      $("tempo-erro").textContent = numero(erro * 100, 1);
      valores = de.map((g, i) => g.map((v, j) => v + (para[i][j] - v) * t));
      atualizar();
    });
  }
  let mexeu = false;
  botoes.forEach((b) => b.addEventListener("click", () => { mexeu = true; mudar(Number(b.dataset.periodo)); }));
  desenhar();
  mudar(parado.matches ? 1 : 0);
  if (!parado.matches) aoEntrar($("calibracao"), () => setTimeout(() => { if (!mexeu) mudar(1); }, 1100), 0.5);

  function desenharGanhos() {
    const s = $("ganhos");
    const estreita = innerWidth < 760;
    const passo = estreita ? 104 : 116;
    const largura = tela(s, passo * 2 + 34);
    const [min, max] = [-0.5, estreita ? 4.4 : 4];
    const x = (v) => ((v - min) / (max - min)) * largura;
    const base = passo * 2;
    const grade = svg(s, "g", { class: "grade" });
    for (let v = min; v <= max + 1e-9; v += 0.1) {
      const cheio = Math.abs(v * 2 - Math.round(v * 2)) < 1e-6;
      svg(grade, "line", { x1: x(v), x2: x(v), y1: 0, y2: base, class: cheio ? "forte" : "" });
    }
    for (const v of [0, 1, 2, 3]) svg(s, "text", { x: x(v), y: base + 24, "text-anchor": "middle" }, v ? `+${v}` : "igual");
    [[estreita ? "Trocar pela rede neural" : "Trocar o modelo clássico pela rede neural", "rede"], [estreita ? "Treinar com dados recentes" : "Treinar o mesmo modelo com dados recentes", "classico"]].forEach(([nome, cor], k) => {
      const [v, lo, hi] = d.ganhos[k].ganho.map((g) => g * 100);
      const y = k * passo + (estreita ? 68 : 74);
      const g = svg(s, "g", { class: `ganho ${cor}` });
      svg(g, "rect", { class: "barra", x: x(0), y: y - 20, width: x(v) - x(0), height: 40 });
      svg(g, "line", { class: "margem", x1: x(lo), x2: x(hi), y1: y, y2: y });
      svg(g, "line", { class: "margem dentro", x1: x(Math.max(lo, 0)), x2: x(v), y1: y, y2: y });
      svg(g, "text", { class: "nome", x: x(0) + 6, y: y - 32 }, nome);
      svg(g, "text", { class: "valor", x: x(hi) + 10, y: y + 8 }, sinal(v, 1));
    });
    svg(s, "line", { class: "zero", x1: x(0), x2: x(0), y1: 0, y2: base });
  }
  desenharGanhos();
  aoMudarLargura(() => { desenhar(); desenharGanhos(); });
}
