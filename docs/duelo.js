// Capítulo 3: dois pacientes fictícios por vez e, depois, os 100 pares do teste.
import { $, DIA28, aoEntrar, novo, numero, parado, svg } from "./comum.js";
import { deepHit, entrada, fineGray } from "./modelo.js";
import { figuraDe, pessoa } from "./pessoas.js";
import { NOMES } from "./paciente.js";

const BASE = { sex: 2, n_doses: 2, covid_vax: 1, VACINA: 2, days_sym: 4 };
const DUPLAS = [
  [{ age: 76, sex: 2, tem: ["CARDIOPATI", "TOSSE", "FEBRE"] }, { age: 58, sex: 1, tem: ["HEPATICA", "SATURACAO", "DISPNEIA"] }],
  [{ age: 70, sex: 1, tem: ["PNEUMOPATI", "DISPNEIA", "SATURACAO"] }, { age: 88, sex: 2, tem: ["NEUROLOGIC"] }],
  [{ age: 81, sex: 1, tem: ["RENAL", "DISPNEIA"] }, { age: 58, sex: 2, tem: ["HEPATICA", "SATURACAO", "DISPNEIA"] }],
  [{ age: 67, sex: 1, tem: ["DIABETES", "TOSSE"] }, { age: 49, sex: 2, tem: ["IMUNODEPRE", "SATURACAO"] }],
];

export function iniciarDuelo(d) {
  const nada = Object.fromEntries(Object.keys(NOMES).map((c) => [c, 2]));
  const paciente = ({ tem, ...resto }) => ({ ...d.exemplos[0].respostas, ...nada, ...BASE, ...resto, ...Object.fromEntries(tem.map((c) => [c, 1])) });
  const lados = [$("lado-0"), $("lado-1")];
  let vez = 0;
  let apontou = null;
  let espera;

  function conta(ficha) {
    const x = entrada(paciente(ficha), d.entrada);
    const classico = fineGray(x, d.finegray)[DIA28];
    const faixa = d.observado.find((o) => classico < o.ate) ?? d.observado.at(-1);
    return { classico, rede: deepHit(x, d.deephit, d.dias)[DIA28], real: faixa.curva[DIA28] };
  }

  function montar() {
    apontou = null;
    clearTimeout(espera);
    $("duelo").classList.remove("respondido");
    DUPLAS[vez].forEach((ficha, k) => {
      const b = lados[k];
      const s = b.querySelector("svg");
      s.replaceChildren();
      pessoa(s, figuraDe(ficha), 60, 255, 3);
      b.querySelector(".quem").textContent = `${ficha.sex === 2 ? "Mulher" : "Homem"}, ${ficha.age} anos`;
      const lista = ficha.tem.map((c) => NOMES[c][1]).join(", ");
      b.querySelector(".tem").textContent = lista[0].toUpperCase() + lista.slice(1);
      b.setAttribute("aria-pressed", false);
      b.disabled = false;
      $(`votos-${k}`).replaceChildren();
      $(`real-${k}`).textContent = "";
      b.querySelector(".aponte").textContent = ficha.sex === 2 ? "Ela corre mais risco" : "Ele corre mais risco";
    });
    $("duelo-frase").textContent = `Dupla ${vez + 1} de ${DUPLAS.length}. Aponte uma pessoa, e depois os dois modelos apontam a deles.`;
    $("outra").hidden = true;
  }

  function apontar(k) {
    if (apontou !== null) return;
    apontou = k;
    const contas = DUPLAS[vez].map(conta);
    const escolhe = (modelo) => (contas[0][modelo] > contas[1][modelo] ? 0 : 1);
    const [c, r] = [escolhe("classico"), escolhe("rede")];
    lados.forEach((b, i) => { b.setAttribute("aria-pressed", i === k); b.disabled = true; });
    $("duelo").classList.add("respondido");
    [["voce", "Você", k], ["classico", "Modelo clássico", c], ["rede", "Rede neural", r]].forEach(([classe, nome, lado], i) => {
      const v = novo("span", { className: `voto ${classe}`, textContent: nome });
      v.style.setProperty("--i", i);
      $(`votos-${lado}`).append(v);
    });
    const real = contas.map((x) => Math.round(x.real * 100));
    real.forEach((v, i) => { $(`real-${i}`).replaceChildren(novo("b", { textContent: v }), " em cada 100 internados com risco parecido morreram"); });
    // a conclusão chega junto com os números, depois dos votos
    const frase = c !== r
      ? "Os modelos discordam entre si. Os números abaixo usam as faixas de risco do modelo clássico, então não servem de desempate."
      : `${c === k ? "Você e os dois modelos apontam a mesma pessoa." : "Os dois modelos apontam a outra pessoa."} Quem corre menos risco às vezes também morre: por isso nenhum modelo acerta sempre.`;
    const concluir = () => {
      $("duelo-frase").textContent = frase;
      $("outra").textContent = vez + 1 < DUPLAS.length ? "Ver outros dois pacientes" : "Voltar à primeira dupla";
      $("outra").hidden = false;
      $("outra").focus({ preventScroll: true });
    };
    if (parado.matches) { concluir(); return; }
    $("duelo-frase").textContent = "Agora os modelos.";
    espera = setTimeout(concluir, 1200);
  }
  lados.forEach((b, k) => b.addEventListener("click", () => apontar(k)));
  $("outra").addEventListener("click", () => {
    vez = (vez + 1) % DUPLAS.length;
    montar();
    lados[0].focus({ preventScroll: true });
  });
  montar();

  // 100 pares por modelo: primeiro os que ficaram na ordem certa, depois os outros.
  const modelos = [["classico", "finegray"], ["rede", "deephit"]].map(([nome, chave]) => {
    const { c } = d.comparacao.find((m) => m.modelo === chave);
    $(`c-${nome}`).textContent = numero(c * 100, 1);
    const s = $(`pares-${nome}`);
    const [w, h] = [30, 40];
    s.setAttribute("viewBox", `0 0 ${w * 10} ${h * 10}`);
    const pares = Array.from({ length: 100 }, (_, i) => {
      const g = svg(s, "g", { class: "par" });
      const [x, y] = [(i % 10) * w, Math.floor(i / 10) * h + h - 5];
      const simples = { altura: 78, ombro: 14, quadril: 9.6, cabelo: "curto", roupa: "calca" };
      pessoa(g, simples, x + 9, y, 0.42, "um");
      pessoa(g, { ...simples, altura: 70 }, x + 21, y, 0.42, "outro"); // quem o modelo não apontou
      return g;
    });
    return { nome, certos: Math.round(c * 100), pares };
  });
  function encher(ate) {
    for (const { nome, certos, pares } of modelos) {
      pares.forEach((p, i) => { p.dataset.estado = i >= ate ? "" : i < certos ? "certo" : "errado"; });
      $(`n-${nome}`).textContent = Math.min(ate, certos);
    }
  }
  let relogio;
  function jogar() {
    cancelAnimationFrame(relogio);
    if (parado.matches) { encher(100); return; }
    let inicio;
    let antes = -1;
    const passo = (agora) => {
      inicio ??= agora;
      const ate = Math.min(100, Math.floor((agora - inicio) / 38));
      if (ate !== antes) encher((antes = ate));
      if (ate < 100) relogio = requestAnimationFrame(passo);
    };
    relogio = requestAnimationFrame(passo);
  }
  encher(100);
  $("rever-pares").addEventListener("click", jogar);
  aoEntrar($("pares"), jogar, 0.4);
}
