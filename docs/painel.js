// Página do projeto. Os números vêm de dados.json (scripts/build_page.py) e a conta, de modelo.js.
import { deepHit, entrada, fineGray } from "./modelo.js";

const SINTOMAS = {
  FEBRE: "Febre", TOSSE: "Tosse", DISPNEIA: "Falta de ar", SATURACAO: "Oxigênio baixo", DESC_RESP: "Desconforto respiratório",
  GARGANTA: "Dor de garganta", FADIGA: "Cansaço", DIARREIA: "Diarreia", VOMITO: "Vômito", DOR_ABD: "Dor abdominal",
  PERD_OLFT: "Perda de olfato", PERD_PALA: "Perda de paladar",
};
const DOENCAS = {
  CARDIOPATI: "Doença do coração", DIABETES: "Diabetes", OBESIDADE: "Obesidade", RENAL: "Doença renal", PNEUMOPATI: "Doença do pulmão",
  ASMA: "Asma", NEUROLOGIC: "Doença neurológica", IMUNODEPRE: "Imunidade baixa", HEPATICA: "Doença do fígado",
  HEMATOLOGI: "Doença do sangue", SIND_DOWN: "Síndrome de Down",
};
const REGIOES = { N: "Norte", NE: "Nordeste", CO: "Centro-Oeste", SE: "Sudeste", S: "Sul" };
const MODELOS = {
  deephit: ["DeepHit", true], deepsurv: ["DeepSurv", true], loghaz: ["Logistic hazard", true],
  finegray: ["Fine-Gray", false], coxcs: ["Cox", false], rsf: ["Random Forest", false],
};
const MEDIDAS = {
  c: {
    nota: "Em 100 pares de pacientes, quantos a mais ou a menos o modelo põe na ordem certa de risco, comparado ao Fine-Gray. À direita é melhor.",
    conclusao: "Nenhuma rede fica claramente à frente. A DeepHit empata com o Fine-Gray.",
  },
  semana: {
    nota: "A mesma conta, só para separar quem morreu nos primeiros 7 dias dos outros. À direita é melhor.",
    conclusao: "Aqui a DeepHit fica à frente do Fine-Gray nas dez amostras de treino.",
  },
  erro: {
    nota: "Diferença do erro médio do risco em 28 dias, em pontos percentuais, comparada ao Fine-Gray. À esquerda é melhor.",
    conclusao: "Nenhuma rede acerta claramente mais o risco. O Random Forest erra bem mais.",
  },
};
const TETO = 0.8; // acima disso há poucos pacientes reais para conferir a previsão
const DIA28 = 27;
const NS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
const cor = (nome) => getComputedStyle(document.documentElement).getPropertyValue(`--${nome}`).trim();
const numero = (v, casas = 0) => v.toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const pct = (v) => (v > TETO ? "mais de 80%" : v < 0.01 ? "menos de 1%" : `${numero(v * 100)}%`);
const sinal = (v, casas) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${numero(Math.abs(v), casas)}`;

function svg(pai, tag, atributos = {}, texto) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(atributos)) e.setAttribute(k, v);
  if (texto !== undefined) e.textContent = texto;
  pai.append(e);
  return e;
}

// O desenho usa a largura real da tela, para o texto não encolher no celular.
function tela(id, altura) {
  const s = $(id);
  const largura = Math.max(260, Math.round(s.getBoundingClientRect().width));
  s.replaceChildren();
  s.setAttribute("viewBox", `0 0 ${largura} ${altura}`);
  s.setAttribute("height", altura);
  return [s, largura];
}

function mostrarDica(evento, titulo, linhas) {
  const d = $("dica");
  const b = document.createElement("b");
  b.textContent = titulo;
  d.replaceChildren(b, ...linhas.filter(Boolean).flatMap((l) => [document.createTextNode(l), document.createElement("br")]));
  d.style.opacity = 1;
  const { width, height } = d.getBoundingClientRect();
  d.style.left = `${Math.max(8, Math.min(evento.clientX + 16, innerWidth - width - 8))}px`;
  d.style.top = `${Math.max(8, evento.clientY - height - 14)}px`;
}
const esconderDica = () => { $("dica").style.opacity = 0; };
function comDica(elemento, conteudo) {
  for (const tipo of ["pointermove", "pointerdown"]) elemento.addEventListener(tipo, (e) => mostrarDica(e, ...conteudo(e)));
  elemento.addEventListener("pointerleave", esconderDica);
}

fetch("dados.json")
  .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status))))
  .then((d) => { $("painel").hidden = false; iniciar(d); })
  .catch((erro) => { $("painel").hidden = true; $("falha").hidden = false; console.error(erro); });

function iniciar(d) {
  const exemplos = d.exemplos.filter((e) => e.nome);
  const fixas = exemplos[0].respostas; // raça, zona, gestação e infecção hospitalar não mudam na página
  const campos = ["age", "sex", "region", "days_sym", "n_doses", "VACINA"];
  let medida = "c";

  for (const [id, lista] of [["sintomas", SINTOMAS], ["doencas", DOENCAS]]) {
    for (const [campo, nome] of Object.entries(lista)) {
      const l = document.createElement("label");
      const i = Object.assign(document.createElement("input"), { type: "checkbox", id: campo });
      l.append(i, nome);
      $(id).append(l);
    }
  }
  const botoes = exemplos.map((e) => {
    const b = Object.assign(document.createElement("button"), { type: "button", textContent: e.nome });
    b.addEventListener("click", () => { preencher(e.respostas); atualizar(b); });
    $("exemplos").append(b);
    return b;
  });
  const medidas = document.querySelectorAll("[data-medida]");
  medidas.forEach((b) => b.addEventListener("click", () => {
    medida = b.dataset.medida;
    medidas.forEach((o) => o.setAttribute("aria-pressed", o === b));
    desenharComparacao();
  }));

  const marcaveis = [...Object.keys(SINTOMAS), ...Object.keys(DOENCAS)];
  function preencher(r) {
    campos.forEach((c) => { $(c).value = r[c]; });
    marcaveis.forEach((c) => { $(c).checked = r[c] === 1; });
  }
  function respostas() {
    const r = { ...fixas, age: Number($("age").value), sex: Number($("sex").value), region: $("region").value };
    for (const c of ["days_sym", "n_doses", "VACINA"]) r[c] = Number($(c).value);
    r.covid_vax = r.n_doses ? 1 : 2;
    marcaveis.forEach((c) => { r[c] = $(c).checked ? 1 : 2; });
    return r;
  }
  const classico = (r) => fineGray(entrada(r, d.entrada), d.finegray);

  function atualizar(botao) {
    botoes.forEach((b) => b.setAttribute("aria-pressed", b === botao));
    const r = respostas();
    $("v-age").textContent = `${r.age} anos`;
    $("v-days_sym").textContent = r.days_sym;
    const fg = classico(r);
    const dh = deepHit(entrada(r, d.entrada), d.deephit, d.dias);
    const risco = fg[DIA28];
    const faixa = d.observado.find((o) => risco < o.ate) ?? d.observado.at(-1);
    for (const [id, v] of [["n-fg", risco], ["n-dh", dh[DIA28]], ["n-obs", faixa.curva[DIA28]]]) {
      $(id).textContent = pct(v);
      $(id).classList.toggle("texto", v > TETO || v < 0.01);
    }
    $("n-fixo").textContent = pct(risco);
    const nomeFaixa = faixa.ate > TETO ? "acima de 80%" : faixa.de ? `de ${numero(faixa.de * 100)}% a ${numero(faixa.ate * 100)}%` : `abaixo de ${numero(faixa.ate * 100)}%`;
    $("parecidos").textContent = `Parecidos: ${numero(faixa.n)} internados de 2023 e 2024 com risco previsto ${nomeFaixa} pelo Fine-Gray.`;
    const doencas = Object.keys(DOENCAS).filter((c) => r[c] === 1).length;
    const avisos = [];
    if (risco > TETO) avisos.push(`Só ${numero(faixa.n)} dos ${numero(d.n_teste)} internados do teste tiveram previsão tão alta, e ${pct(faixa.curva[DIA28])} deles morreram em até 28 dias. Neste extremo o modelo exagera.`);
    if (doencas >= 5) avisos.push("Cinco ou mais dessas doenças juntas aparecem em menos de 1 a cada 250 internados. A previsão tem pouco apoio nos dados.");
    if (r.n_doses >= 3) avisos.push("Com três ou quatro doses a previsão é uma extrapolação: quase não havia casos assim em 2020 e 2021.");
    $("alerta").hidden = !avisos.length;
    $("alerta").textContent = avisos.join(" ");
    desenharCurvas(fg, dh, faixa.curva);
    desenharEfeitos(r, risco);
  }

  function desenharCurvas(fg, dh, obs) {
    const altura = 300;
    const [s, largura] = tela("curvas", altura);
    const [x0, x1, y0, y1] = [44, largura - 8, altura - 44, 14];
    const pico = Math.max(fg.at(-1), dh.at(-1), obs.at(-1));
    const topo = [0.1, 0.2, 0.4, 0.6].find((t) => pico * 1.08 <= t) ?? TETO;
    const x = (dia) => x0 + (dia / 60) * (x1 - x0);
    const y = (v) => y0 - (Math.min(v, topo) / topo) * (y0 - y1);
    for (let k = 0; k <= 4; k++) {
      const v = (topo * k) / 4;
      svg(s, "line", { x1: x0, x2: x1, y1: y(v), y2: y(v), stroke: cor("linha") });
      svg(s, "text", { x: x0 - 8, y: y(v) + 5, "text-anchor": "end", class: "eixo" }, `${numero(v * 100, topo === 0.1 && k % 2 ? 1 : 0)}%`);
    }
    for (const dia of [0, 7, 14, 28, 42, 60]) svg(s, "text", { x: x(dia), y: y0 + 20, "text-anchor": dia === 60 ? "end" : "middle", class: "eixo" }, dia);
    svg(s, "text", { x: (x0 + x1) / 2, y: altura - 4, "text-anchor": "middle", class: "eixo" }, "dias desde a internação");
    svg(s, "line", { x1: x(28), x2: x(28), y1, y2: y0, stroke: cor("contexto"), "stroke-width": 1 });
    const caminho = (c) => {
      const fim = c.findIndex((v) => v > TETO); // a curva para onde a previsão deixa de ter apoio
      const pontos = (fim < 0 ? c : c.slice(0, fim + 1)).map((v, i) => `${x(d.dias[i]).toFixed(1)},${y(v).toFixed(1)}`);
      return `M${x(0)},${y(0)}L${pontos.join("L")}`;
    };
    for (const [c, tinta, traco] of [[obs, "tinta", "6 4"], [dh, "rede", ""], [fg, "classico", ""]]) {
      svg(s, "path", { d: caminho(c), fill: "none", stroke: cor(tinta), "stroke-width": tinta === "tinta" ? 1.75 : 2.5, "stroke-dasharray": traco, "stroke-linejoin": "round" });
    }
    const guia = svg(s, "line", { y1, y2: y0, stroke: cor("tinta"), opacity: 0 });
    const alvo = svg(s, "rect", { x: x0, y: y1, width: x1 - x0, height: y0 - y1, fill: "transparent" });
    comDica(alvo, (e) => {
      const caixa = s.getBoundingClientRect();
      const dia = Math.min(59, Math.max(1, Math.round(((e.clientX - caixa.left - x0) / (x1 - x0)) * 60)));
      guia.setAttribute("x1", x(dia)); guia.setAttribute("x2", x(dia)); guia.setAttribute("opacity", 0.5);
      return [`Até o dia ${dia}`, [`Fine-Gray: ${pct(fg[dia - 1])}`, `DeepHit: ${pct(dh[dia - 1])}`, `Internados parecidos: ${pct(obs[dia - 1])}`]];
    });
    alvo.addEventListener("pointerleave", () => guia.setAttribute("opacity", 0));
  }

  function desenharEfeitos(r, risco) {
    const sem = (troca) => (risco - classico({ ...r, ...troca })[DIA28]) * 100;
    const itens = [];
    if (r.sex === 1) itens.push(["Sexo masculino", sem({ sex: 2 })]);
    if (r.region !== "SE") itens.push([`Hospital no ${REGIOES[r.region]}`, sem({ region: "SE" })]);
    if (r.n_doses) itens.push([`${r.n_doses} ${r.n_doses === 1 ? "dose" : "doses"} de covid`, sem({ n_doses: 0, covid_vax: 2 })]);
    if (r.VACINA === 1) itens.push(["Vacina da gripe", sem({ VACINA: 2 })]);
    for (const [c, nome] of Object.entries({ ...SINTOMAS, ...DOENCAS })) if (r[c] === 1) itens.push([nome, sem({ [c]: 2 })]);
    itens.sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
    const alto = risco > TETO;
    const vistos = alto ? [] : itens.slice(0, 8);
    $("efeitos-nota").textContent = alto
      ? "Com risco acima de 80%, tirar uma resposta quase não muda a conta. Desmarque algumas para ver o peso de cada uma."
      : !itens.length ? "Nenhuma resposta marcada além da idade."
        : `Comparação com o mesmo paciente sem o item, do sexo feminino, no Sudeste ou sem a vacina.${itens.length > 8 ? " Aqui estão as oito maiores." : ""} São associações, não causas.`;
    const passo = 28;
    const [s, largura] = tela("efeitos", Math.max(1, vistos.length * passo));
    if (!vistos.length) return;
    const maior = Math.max(1, ...vistos.map((i) => Math.abs(i[1])));
    const [a, b] = [186, largura - 48];
    const temNegativo = vistos.some((i) => i[1] < 0);
    const temPositivo = vistos.some((i) => i[1] > 0);
    const zero = temNegativo && temPositivo ? (a + b) / 2 : temNegativo ? b : a;
    const escala = (temNegativo && temPositivo ? (b - a) / 2 : b - a) / maior;
    vistos.forEach(([nome, v], k) => {
      const y = k * passo;
      const g = svg(s, "g");
      svg(g, "rect", { x: 0, y, width: largura, height: passo, fill: "transparent" });
      svg(g, "text", { x: 0, y: y + 19 }, nome);
      svg(g, "rect", { x: v < 0 ? zero + v * escala : zero, y: y + 6, width: Math.max(1.5, Math.abs(v) * escala), height: 16, rx: 3, fill: cor(v < 0 ? "rede" : "classico") });
      svg(g, "text", { x: largura, y: y + 19, "text-anchor": "end" }, sinal(v, 1));
      comDica(g, () => [nome, [`${v < 0 ? "Tira" : "Soma"} ${numero(Math.abs(v), 1)} pontos do risco previsto deste paciente`]]);
    });
    svg(s, "line", { x1: zero, x2: zero, y1: 0, y2: vistos.length * passo, stroke: cor("tinta") });
  }

  function desenharComparacao() {
    const emPares = medida !== "erro";
    const linhas = [...d.comparacao].sort((a, b) => (emPares ? b[medida] - a[medida] : a.erro - b.erro));
    const { nota, conclusao } = MEDIDAS[medida];
    $("comp-nota").textContent = nota;
    $("comp-conclusao").textContent = conclusao;
    const passo = 40;
    const altura = linhas.length * passo + 34;
    const [s, largura] = tela("comparacao", altura);
    const valores = linhas.flatMap((m) => [...(m[`${medida}_dif`] ?? [0]), ...m[`${medida}_treinos`]]);
    const [menor, maior] = [Math.min(...valores) * 100, Math.max(...valores) * 100];
    const folga = (maior - menor) * 0.05;
    const [a, b] = [122, largura - 10];
    const x = (v) => a + ((v - menor + folga) / (maior - menor + 2 * folga)) * (b - a);
    const base = linhas.length * passo;
    const passoEixo = emPares ? 0.5 : 2;
    for (let v = Math.ceil((menor - folga) / passoEixo) * passoEixo; v <= maior + folga; v += passoEixo) {
      svg(s, "line", { x1: x(v), x2: x(v), y1: 0, y2: base, stroke: cor(Math.abs(v) < 1e-9 ? "tinta" : "linha") });
      if (emPares && Math.abs(v % 1) > 1e-9 && largura < 420) continue;
      svg(s, "text", { x: x(v), y: base + 20, "text-anchor": "middle", class: "eixo" }, Math.abs(v) < 1e-9 ? "0" : sinal(v, emPares ? 1 : 0));
    }
    linhas.forEach((m, k) => {
      const y = k * passo + passo / 2;
      const [nome, rede] = MODELOS[m.modelo];
      const tinta = cor(rede ? "rede" : "classico");
      const dif = m[`${medida}_dif`];
      const g = svg(s, "g");
      svg(g, "rect", { x: 0, y: y - passo / 2, width: largura, height: passo, fill: "transparent" });
      svg(g, "text", { x: 0, y: y + 5 }, nome);
      m[`${medida}_treinos`].forEach((v, i) => svg(g, "circle", { cx: x(v * 100), cy: y + (i % 2 ? 9 : -9), r: 3, fill: tinta, opacity: 0.45 }));
      if (dif) svg(g, "line", { x1: x(dif[1] * 100), x2: x(dif[2] * 100), y1: y, y2: y, stroke: tinta, "stroke-width": 2 });
      svg(g, "circle", { cx: x(dif ? dif[0] * 100 : 0), cy: y, r: 6, fill: tinta, stroke: "#fff", "stroke-width": 2 });
      comDica(g, () => [nome, [
        emPares ? `Ordem certa em ${numero(m[medida] * 100, 1)} de 100 pares` : `Erro médio de ${numero(m.erro * 100, 1)} pontos`,
        dif ? `Diferença: ${sinal(dif[0] * 100, 2)} (de ${sinal(dif[1] * 100, 2)} a ${sinal(dif[2] * 100, 2)})` : "Referência da comparação",
        m.modelo === "rsf" ? "Um treino" : "Média de dez amostras de treino",
      ]]);
    });
  }

  function preencherTabela() {
    $("tabela").replaceChildren(...[...d.comparacao].sort((a, b) => b.c - a.c).map((m) => {
      const tr = document.createElement("tr");
      for (const [texto, classe] of [[MODELOS[m.modelo][0], ""], [`${numero(m.c * 100, 1)} em 100`, "n"], [`${numero(m.erro * 100, 1)} pontos`, "n"]]) {
        const td = document.createElement("td");
        td.className = classe;
        td.textContent = texto;
        tr.append(td);
      }
      return tr;
    }));
  }

  function desenharCalibracao() {
    const altura = 380;
    const [s, largura] = tela("calibracao", altura);
    const [x0, x1, y0, y1, topo] = [44, largura - 10, altura - 48, 12, 0.7];
    const x = (v) => x0 + (v / topo) * (x1 - x0);
    const y = (v) => y0 - (v / topo) * (y0 - y1);
    for (const v of [0, 0.2, 0.4, 0.6]) {
      svg(s, "line", { x1: x0, x2: x1, y1: y(v), y2: y(v), stroke: cor("linha") });
      svg(s, "text", { x: x0 - 8, y: y(v) + 5, "text-anchor": "end", class: "eixo" }, `${v * 100}%`);
      svg(s, "text", { x: x(v), y: y0 + 20, "text-anchor": "middle", class: "eixo" }, `${v * 100}%`);
    }
    svg(s, "text", { x: (x0 + x1) / 2, y: altura - 6, "text-anchor": "middle", class: "eixo" }, "risco previsto em 28 dias");
    svg(s, "text", { x: x0 + 4, y: y1 + 8, class: "eixo" }, "morreram em até 28 dias");
    svg(s, "line", { x1: x(0), y1: y(0), x2: x(topo), y2: y(topo), stroke: cor("leve"), "stroke-width": 1.5, "stroke-dasharray": "6 4" });
    for (const [chave, nome, tinta] of [["treino", "2020 e 2021", "contexto"], ["teste", "2023 e 2024", "classico"]]) {
      const pontos = d.calibracao[chave];
      svg(s, "path", { d: `M${pontos.map(([p, o]) => `${x(p)},${y(o)}`).join("L")}`, fill: "none", stroke: cor(tinta), "stroke-width": 2 });
      pontos.forEach(([p, o]) => {
        const g = svg(s, "g");
        svg(g, "circle", { cx: x(p), cy: y(o), r: 14, fill: "transparent" });
        svg(g, "circle", { cx: x(p), cy: y(o), r: 5.5, fill: cor(tinta), stroke: "#fff", "stroke-width": 2 });
        comDica(g, () => [nome, [`Previsto: ${pct(p)}`, `Morreram: ${pct(o)}`]]);
      });
    }
  }

  function desenharGanhos() {
    const nomes = { rede: ["Trocar pela DeepHit", "rede"], recente: ["Treinar com dados recentes", "classico"] };
    const passo = 56;
    const [s, largura] = tela("ganhos", d.ganhos.length * passo);
    const maior = Math.max(...d.ganhos.map((g) => g.ganho[2]));
    const menor = Math.min(0, ...d.ganhos.map((g) => g.ganho[1]));
    const x = (v) => ((v - menor) / (maior - menor)) * (largura - 56);
    d.ganhos.forEach(({ nome, ganho: [v, lo, hi] }, k) => {
      const y = k * passo;
      const [titulo, tinta] = nomes[nome];
      const g = svg(s, "g");
      svg(g, "rect", { x: 0, y, width: largura, height: passo, fill: "transparent" });
      svg(g, "text", { x: 0, y: y + 16 }, titulo);
      svg(g, "rect", { x: Math.min(x(0), x(v)), y: y + 24, width: Math.abs(x(v) - x(0)), height: 18, rx: 3, fill: cor(tinta) });
      svg(g, "line", { x1: x(lo), x2: x(hi), y1: y + 33, y2: y + 33, stroke: cor("tinta"), "stroke-width": 1.5 });
      svg(g, "text", { x: x(hi) + 8, y: y + 38 }, sinal(v * 100, 1));
      svg(g, "line", { x1: x(0), x2: x(0), y1: y + 21, y2: y + 45, stroke: cor("tinta") });
      comDica(g, () => [titulo, [`${sinal(v * 100, 1)} pares em 100 (de ${sinal(lo * 100, 1)} a ${sinal(hi * 100, 1)})`]]);
    });
  }

  function redesenhar() { desenharComparacao(); desenharCalibracao(); desenharGanhos(); }
  $("form").addEventListener("input", () => atualizar());
  $("form").addEventListener("submit", (e) => e.preventDefault());
  preencher(exemplos[0].respostas);
  atualizar(botoes[0]);
  preencherTabela();
  redesenhar();
  let largura = innerWidth;
  addEventListener("resize", () => {
    if (innerWidth === largura) return;
    largura = innerWidth;
    atualizar(botoes.find((b) => b.getAttribute("aria-pressed") === "true"));
    redesenhar();
  });
}
