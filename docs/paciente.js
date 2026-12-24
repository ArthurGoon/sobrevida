// Capítulos 1 e 2: o paciente, as 100 pessoas, a tira dos 28 dias e o que muda a previsão.
import { $, DIA28, TETO, aoMudarLargura, levar, novo, numero, parado, svg, tela } from "./comum.js";
import { deepHit, entrada, fineGray } from "./modelo.js";
import { ALTURA, figuraDe, multidao, ordemEspalhada, pessoa } from "./pessoas.js";

// Nome no botão, nome no meio da frase.
const SINTOMAS = {
  DISPNEIA: ["Falta de ar", "falta de ar"], SATURACAO: ["Oxigênio baixo", "oxigênio baixo"],
  FEBRE: ["Febre", "febre"], TOSSE: ["Tosse", "tosse"],
  DESC_RESP: ["Desconforto respiratório", "desconforto respiratório"], GARGANTA: ["Dor de garganta", "dor de garganta"],
  FADIGA: ["Cansaço", "cansaço"], DIARREIA: ["Diarreia", "diarreia"], VOMITO: ["Vômito", "vômito"],
  DOR_ABD: ["Dor abdominal", "dor abdominal"], PERD_OLFT: ["Perda de olfato", "perda de olfato"],
  PERD_PALA: ["Perda de paladar", "perda de paladar"],
};
const DOENCAS = {
  CARDIOPATI: ["Doença do coração", "doença do coração"], DIABETES: ["Diabetes", "diabetes"],
  RENAL: ["Doença renal", "doença renal"], OBESIDADE: ["Obesidade", "obesidade"],
  PNEUMOPATI: ["Doença do pulmão", "doença do pulmão"], ASMA: ["Asma", "asma"],
  NEUROLOGIC: ["Doença neurológica", "doença neurológica"], IMUNODEPRE: ["Imunidade baixa", "imunidade baixa"],
  HEPATICA: ["Doença do fígado", "doença do fígado"], HEMATOLOGI: ["Doença do sangue", "doença do sangue"],
  SIND_DOWN: ["Síndrome de Down", "síndrome de Down"],
};
export const NOMES = { ...SINTOMAS, ...DOENCAS };
const A_VISTA = 4; // de cada grupo, quantas respostas ficam sempre na tela
const REGIOES = { N: "Norte", NE: "Nordeste", CO: "Centro-Oeste", SE: "Sudeste", S: "Sul" };
const LEITURAS = ["classico", "rede", "real"];
const FIGURA_SIMPLES = { altura: 78, ombro: 14, quadril: 9.6, cabelo: "curto", roupa: "calca" };
const PASSAGEM = 5600; // tempo dos 28 dias

const pessoasDe = (risco) => (risco < 0.01 ? 0 : Math.round(Math.min(risco, TETO) * 100));
const contagem = (risco) => (risco > TETO ? "80+" : risco < 0.01 ? "menos de 1" : numero(risco * 100));
const mortes = (risco) => (risco < 0.015 ? "morte" : "mortes");

export function iniciarPaciente(d) {
  const fixas = d.exemplos[0].respostas; // raça, zona, gestação e infecção hospitalar não mudam aqui
  const marcaveis = Object.keys(NOMES);
  const classico = (r) => fineGray(entrada(r, d.entrada), d.finegray);
  const estado = { r: { ...fixas }, dia: 28, leitura: "classico", comparar: null, curvas: null, faixa: null };

  // As 100 pessoas
  const colunas = innerWidth < 760 ? 20 : 25;
  const pessoas = multidao($("multidao"), colunas);
  const ordem = ordemEspalhada(pessoas.length, colunas);
  let parar = () => {};
  let tocada = false;
  let passando = false;
  let vistas = null; // o que está escrito agora em cada leitura, para os números andarem até o valor novo

  // Controles
  const exemplos = d.exemplos.filter((e) => e.nome).map((e) => {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    s.setAttribute("viewBox", `0 0 34 ${ALTURA + 4}`);
    s.setAttribute("aria-hidden", "true");
    pessoa(s, figuraDe(e.respostas), 17, ALTURA + 2, 1);
    const b = novo("button", { type: "button" }, s, novo("span", { textContent: e.nome }));
    b.addEventListener("click", () => { preencher(e.respostas); mudou(); });
    $("exemplos").append(b);
    return [b, e.respostas];
  });
  for (const [id, lista] of [["sintomas", SINTOMAS], ["doencas", DOENCAS]]) {
    Object.entries(lista).forEach(([campo, [nome]], k) => {
      const i = novo("input", { type: "checkbox", id: campo });
      $(k < A_VISTA ? id : `${id}-mais`).append(novo("label", { className: "marca" }, i, novo("span", { textContent: nome })));
    });
  }

  const escolha = (nome) => document.querySelector(`input[name=${nome}]:checked`).value;
  const marcar = (nome, valor) => { document.querySelector(`input[name=${nome}][value="${valor}"]`).checked = true; };
  function preencher(r) {
    for (const c of ["age", "region", "days_sym"]) $(c).value = r[c];
    for (const c of ["sex", "n_doses", "VACINA"]) marcar(c, r[c]);
    marcaveis.forEach((c) => { $(c).checked = r[c] === 1; });
  }
  function respostas() {
    const r = { ...fixas, age: Number($("age").value), region: $("region").value, days_sym: Number($("days_sym").value) };
    for (const c of ["sex", "n_doses", "VACINA"]) r[c] = Number(escolha(c));
    r.covid_vax = r.n_doses ? 1 : 2;
    marcaveis.forEach((c) => { r[c] = $(c).checked ? 1 : 2; });
    return r;
  }

  const curva = () => estado.curvas[estado.leitura];

  function mudou(evento) {
    tocada = true;
    parar();
    estado.dia = 28;
    estado.comparar = null;
    refazer(evento?.target.type === "range" ? 0 : 600); // arrastando, o número anda junto com a mão
  }

  // Refaz a conta e tudo que depende dela
  function refazer(ms = 600) {
    const r = (estado.r = respostas());
    const x = entrada(r, d.entrada);
    const fg = fineGray(x, d.finegray);
    const risco = fg[DIA28];
    estado.faixa = d.observado.find((o) => risco < o.ate) ?? d.observado.at(-1);
    estado.curvas = { classico: fg, rede: deepHit(x, d.deephit, d.dias), real: estado.faixa.curva };

    $("form-titulo").textContent = r.sex === 2 ? "A paciente" : "O paciente";
    $("v-age").textContent = r.age;
    $("v-days_sym").textContent = r.days_sym === 1 ? "1 dia" : `${r.days_sym} dias`;
    exemplos.forEach(([b, e]) => b.setAttribute("aria-pressed", Object.keys(e).every((c) => e[c] === r[c])));
    const outras = marcaveis.filter((c) => r[c] === 1 && $(c).closest("details")).length;
    $("resumo-mais").textContent = [
      r.n_doses ? `${r.n_doses} ${r.n_doses === 1 ? "dose" : "doses"} de covid` : "sem vacina de covid",
      { 1: "vacina da gripe", 2: "sem vacina da gripe", 9: "vacina da gripe: não sabe" }[r.VACINA],
      REGIOES[r.region], outras && `mais ${outras} ${outras === 1 ? "resposta" : "respostas"}`,
    ].filter(Boolean).join(", ");
    avisar(r, risco);
    $("porque").hidden = pessoasDe(risco) - pessoasDe(estado.faixa.curva[DIA28]) < 2;
    listarEfeitos(r, risco);
    desenharTira();
    const novas = Object.fromEntries(LEITURAS.map((l) => [l, estado.curvas[l][DIA28]]));
    const antes = vistas ?? novas;
    parar = levar(0, 1, vistas ? ms : 0, (t) => {
      vistas = Object.fromEntries(LEITURAS.map((l) => [l, antes[l] + (novas[l] - antes[l]) * t]));
      escreverContagens();
      titular();
      mostrar();
    });
  }

  // Na legenda, a mesma figura da multidão: contorno para quem morre, cheia para os demais
  function item(classe, conta, texto) {
    const figura = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    figura.setAttribute("viewBox", `0 0 34 ${ALTURA + 4}`);
    figura.setAttribute("aria-hidden", "true");
    pessoa(figura, FIGURA_SIMPLES, 17, ALTURA + 2, 1).dataset.estado = classe;
    return novo("span", { className: "item" }, figura, novo("span", {}, novo("b", { textContent: conta }), ` ${texto}`));
  }
  let legendaAtual = "";
  function escreverLegenda(...itens) {
    const chave = JSON.stringify(itens);
    if (chave === legendaAtual) return;
    legendaAtual = chave;
    $("legenda").replaceChildren(...itens.map((i) => item(...i)));
  }

  // Termina a passagem dos números, para o título nunca ficar no paciente anterior
  function assentar() {
    parar();
    vistas = Object.fromEntries(LEITURAS.map((l) => [l, estado.curvas[l][DIA28]]));
    escreverContagens();
    titular();
  }

  function escreverContagens() {
    for (const nome of LEITURAS) {
      const { dia } = estado;
      const v = dia === 28 ? vistas[nome] : dia ? estado.curvas[nome][dia - 1] : 0;
      $(`l-${nome}`).textContent = v > TETO ? "80+" : v > 0 && v < 0.01 ? "<1" : numero(v * 100);
    }
  }

  function titular() {
    const risco = vistas[estado.leitura];
    const { sex, age } = estado.r;
    const quem = `${sex === 2 ? "esta mulher" : "este homem"} de ${age} anos`;
    const [antes, meio] = {
      classico: [`De cada 100 pacientes como ${quem}, o modelo prevê `, " no hospital em até 28 dias."],
      rede: [`De cada 100 pacientes como ${quem}, a rede prevê `, " no hospital em até 28 dias."],
      real: ["De cada 100 internados com risco parecido, houve ", " no hospital em até 28 dias."],
    }[estado.leitura];
    $("titulo").dataset.leitura = estado.leitura;
    $("titulo").replaceChildren(antes, novo("strong", { textContent: `${contagem(risco)} ${mortes(risco)}` }), meio);
  }

  function avisar(r, risco) {
    const avisos = [];
    const { n, curva: c } = estado.faixa;
    if (risco > TETO) avisos.push(`Só ${numero(n)} dos ${numero(d.n_teste)} internados do teste tiveram previsão tão alta, e ${numero(c[DIA28] * 100)} em cada 100 deles morreram em até 28 dias. Neste extremo o modelo exagera, por isso a página para em 80.`);
    if (Object.keys(DOENCAS).filter((k) => r[k] === 1).length >= 5) avisos.push("Cinco ou mais dessas doenças juntas aparecem em menos de 1 a cada 250 internados. A previsão tem pouco apoio nos dados.");
    if (r.n_doses >= 3) avisos.push("Com três ou quatro doses a previsão é uma extrapolação: quase não havia casos assim em 2020 e 2021.");
    $("alerta").hidden = !avisos.length;
    $("alerta").textContent = avisos.join(" ");
  }

  // Quem muda de estado entre as 100 pessoas
  function mostrar() {
    const { dia, comparar } = estado;
    const palco = $("palco");
    palco.dataset.leitura = estado.leitura;
    palco.classList.toggle("comparando", Boolean(comparar));
    if (!comparar) $("efeitos").querySelectorAll("[aria-pressed=true]").forEach((b) => b.setAttribute("aria-pressed", false));
    const risco = dia === 28 ? vistas[estado.leitura] : dia ? curva()[dia - 1] : 0;
    const atual = pessoasDe(risco);
    const [menos, mais] = comparar ? [Math.min(comparar.sem, comparar.com), Math.max(comparar.sem, comparar.com)] : [atual, atual];
    const estadoNovo = comparar && comparar.com > comparar.sem ? "a-mais" : "a-menos";
    ordem.forEach((quem, posicao) => {
      const classe = posicao < menos ? "partiu" : posicao < mais ? estadoNovo : "";
      const p = pessoas[quem];
      if (p.dataset.estado !== classe) p.dataset.estado = classe;
    });
    for (const nome of LEITURAS) $(`b-${nome}`).setAttribute("aria-pressed", nome === estado.leitura && !comparar);

    const estreita = innerWidth < 760;
    escreverContagens();
    $("legenda").setAttribute("aria-live", passando ? "off" : "polite");
    if (comparar) {
      const sobe = comparar.com > comparar.sem;
      const [semEla, comEla] = comparar.casos;
      escreverLegenda(
        ["partiu", menos, `${menos === 1 ? "morte" : "mortes"} ${sobe ? semEla : comEla}`],
        [estadoNovo, `${mais - menos} a ${sobe ? "mais" : "menos"}`, estreita ? "" : sobe ? comEla : `do que ${semEla}`],
      );
    } else {
      const verbo = estado.leitura === "real" ? ["morreu", "morreram"] : ["morte prevista", "mortes previstas"];
      const passou = risco > TETO;
      escreverLegenda(
        ["partiu", passou ? "80+" : atual, `${verbo[atual === 1 ? 0 : 1]} até o dia ${dia}`],
        ["segue", passou ? "até 20" : 100 - atual, estreita ? "os demais" : "tiveram alta ou seguem internados"],
      );
    }
    marcarDia();
    $("passar").classList.toggle("passando", passando);
    $("passar").setAttribute("aria-label", passando ? "Pausar" : "Passar os 28 dias");
    $("dia").setAttribute("aria-valuetext", `Dia ${dia}: ${atual} de 100`);
  }

  // Tira de papel: um quadrado por dia, pessoas na vertical
  let escala;
  function desenharTira() {
    const s = $("tira");
    const estreita = innerWidth < 760;
    const altura = estreita ? 112 : 146;
    const largura = tela(s, altura);
    const [x0, x1, y0, y1] = [0, largura - (estreita ? 104 : 150), altura - 26, 8];
    const pico = Math.max(...LEITURAS.map((l) => pessoasDe(estado.curvas[l][DIA28])), 1);
    const topo = [5, 10, 20, 30, 40, 60, 80].find((t) => pico <= t * 0.96) ?? 80;
    const x = (dia) => x0 + (dia / 28) * (x1 - x0);
    const y = (v) => y0 - (Math.min(v, topo) / topo) * (y0 - y1);
    escala = { x, y, y0, y1, topo };
    const grade = svg(s, "g", { class: "grade" });
    for (let dia = 0; dia <= 28; dia++) svg(grade, "line", { x1: x(dia), x2: x(dia), y1, y2: y0, class: dia % 7 ? "" : "forte" });
    const [fino, grosso] = topo <= 10 ? [1, 5] : topo <= 40 ? [2, 10] : [5, 20];
    for (let v = 0; v <= topo; v += fino) svg(grade, "line", { x1: x0, x2: x1, y1: y(v), y2: y(v), class: v % grosso ? "" : "forte" });
    for (const dia of estreita ? [0, 14, 28] : [0, 7, 14, 21, 28]) {
      svg(s, "text", { x: x(dia), y: altura - 6, "text-anchor": dia ? "middle" : "start", class: "tique" }, dia ? `dia ${dia}` : "internação");
    }
    for (const v of [topo / 2, topo]) if (Number.isInteger(v)) svg(s, "text", { x: x0 + 5, y: y(v) + 15, class: "medida" }, v === topo ? `${v} em 100` : v);

    const linha = (l) => `M${x(0)} ${y0}L${estado.curvas[l].slice(0, 28).map((v, i) => `${x(i + 1).toFixed(1)} ${y(v * 100).toFixed(1)}`).join("L")}`;
    const nomes = { classico: "modelo clássico", rede: "rede neural", real: "aconteceu" };
    const fins = LEITURAS.map((l) => ({ l, v: estado.curvas[l][DIA28], y: y(estado.curvas[l][DIA28] * 100) })).sort((a, b) => a.y - b.y);
    const passo = 19;
    fins.forEach((f, k) => { f.t = Math.max(f.y, k ? fins[k - 1].t + passo : 16); });
    const sobra = fins.at(-1).t - (y0 + 2);
    if (sobra > 0) for (let k = fins.length - 1, limite = y0 + 2; k >= 0; k--, limite -= passo) fins[k].t = Math.min(fins[k].t, limite);
    for (const { l, y: yf, t } of [...fins].sort((a, b) => (a.l === estado.leitura) - (b.l === estado.leitura))) {
      const g = svg(s, "g", { class: `curva ${l} ${l === estado.leitura ? "ativa" : ""}` });
      svg(g, "path", { d: linha(l) });
      svg(g, "path", { class: "guia", d: `M${x1 + 2} ${yf.toFixed(1)}L${x1 + 12} ${t.toFixed(1)}` });
      svg(g, "text", { x: x1 + 16, y: t + 5 }, estreita && l === "classico" ? "clássico" : nomes[l]);
    }
    const marca = svg(s, "g", { id: "marca-dia" });
    svg(marca, "line", { y1: y1 - 4, y2: y0 });
    svg(marca, "circle", { r: 9 });
    svg(marca, "path", { d: "M-3 -3L-3 3M0 -3L0 3M3 -3L3 3" });
    svg(marca, "text", { y: altura - 4, "text-anchor": "middle" });
    Object.assign($("dia").style, { left: `${x0 - 14}px`, width: `${x1 - x0 + 28}px`, height: `${y0}px` });
    marcarDia();
  }
  function marcarDia() {
    const marca = $("marca-dia");
    if (!marca) return;
    const v = estado.dia ? curva()[estado.dia - 1] * 100 : 0;
    const yv = escala.y(v);
    marca.setAttribute("transform", `translate(${escala.x(estado.dia)} 0)`);
    marca.querySelector("circle").setAttribute("cy", yv);
    marca.querySelector("path").setAttribute("transform", `translate(0 ${yv})`);
    marca.setAttribute("class", estado.leitura);
    const rotulo = marca.querySelector("text");
    rotulo.textContent = estado.dia ? `dia ${estado.dia}` : "internação";
    rotulo.setAttribute("text-anchor", estado.dia ? "middle" : "start");
    for (const t of $("tira").querySelectorAll(".tique")) {
      t.classList.toggle("coberto", Math.abs(Number(t.getAttribute("x")) - escala.x(estado.dia)) < 76);
    }
    if (Number($("dia").value) !== estado.dia) $("dia").value = estado.dia;
  }

  function passarOsDias() {
    assentar();
    estado.comparar = null;
    const de = estado.dia >= 28 ? 0 : estado.dia;
    passando = true;
    estado.dia = de;
    mostrar(); // o botão vira pausa no mesmo instante
    const andar = levar(0, 1, PASSAGEM * (1 - de / 28), (t) => {
      // devolve ao tempo o passo igual: os dias não aceleram nem freiam
      const dia = Math.round(de + (1 - (1 - t) ** (1 / 3)) * (28 - de));
      if (dia !== estado.dia) { estado.dia = dia; mostrar(); }
    }, () => { passando = false; mostrar(); });
    parar = () => { andar(); passando = false; parar = () => {}; };
  }

  // Capítulo 2: o que cada resposta muda, em pessoas
  function listarEfeitos(r, risco) {
    const itens = [];
    const item = (nome, frase, troca, casos = [`sem ${frase}`, `com ${frase}`], detalhe = "") => {
      const sem = Math.round(classico({ ...r, ...troca })[DIA28] * 100);
      const com = Math.round(risco * 100);
      if (sem !== com) itens.push({ nome, frase, sem, com, casos, detalhe });
    };
    if (r.age >= 28) item(`${r.age} anos, em vez de ${r.age - 10}`, `${r.age} anos, em vez de ${r.age - 10}`, { age: r.age - 10 }, [`aos ${r.age - 10} anos`, `aos ${r.age} anos`], "idade");
    if (r.sex === 1) item("Sexo masculino", "sexo masculino", { sex: 2 }, ["se fosse mulher", "sendo homem"]);
    if (r.region !== "SE") item(`Hospital no ${REGIOES[r.region]}, em vez do Sudeste`, `hospital no ${REGIOES[r.region]}`, { region: "SE" }, ["no Sudeste", `no ${REGIOES[r.region]}`]);
    if (r.n_doses) item(`${r.n_doses} ${r.n_doses === 1 ? "dose" : "doses"} contra covid`, `${r.n_doses} ${r.n_doses === 1 ? "dose" : "doses"} contra covid`, { n_doses: 0, covid_vax: 2 }, ["sem vacina de covid", `com ${r.n_doses} ${r.n_doses === 1 ? "dose" : "doses"} de vacina`]);
    if (r.VACINA === 1) item("Vacina da gripe", "vacina da gripe", { VACINA: 2 });
    for (const [c, [nome, frase]] of Object.entries(NOMES)) if (r[c] === 1) item(nome, frase, { [c]: 2 });
    const alto = risco > TETO;
    itens.sort((a, b) => Math.abs(b.com - b.sem) - Math.abs(a.com - a.sem));
    const vistos = alto ? [] : itens.slice(0, 6);
    const maior = itens.find((i) => i.com > i.sem);
    const quem = r.sex === 2 ? "Nesta paciente" : "Neste paciente";
    $("efeitos-titulo").textContent = alto || !maior ? `${quem}, nenhuma resposta sozinha explica o risco previsto`
      : maior.detalhe === "idade" ? `${quem}, dez anos de idade são o que mais aumenta o risco previsto`
        : `${quem}, ${maior.frase} é a resposta que mais aumenta o risco previsto`;
    $("efeitos-nota").textContent = alto ? "A página para de contar em 80, então a diferença de cada resposta não aparece aqui. Desmarque algumas para ver."
      : vistos.length ? "Mortes previstas em 100 pacientes, sem e com cada resposta. Toque em uma linha para ver a diferença entre as 100 pessoas. A conta diz quantas, não quais."
        : "Nenhuma das respostas marcadas muda a contagem em 100 pessoas.";
    $("efeitos").replaceChildren(...vistos.map((i) => {
      const dif = i.com - i.sem;
      const b = novo("button", { type: "button" },
        novo("span", { className: "nome", textContent: i.nome }),
        novo("span", { className: "conta" }, `${i.sem} `, novo("em", { textContent: "→", ariaHidden: "true" }), novo("span", { className: "oculto", textContent: " para " }), novo("b", { textContent: i.com })),
        fila(dif), novo("span", { className: `dif ${dif > 0 ? "sobe" : "desce"}`, textContent: `${Math.abs(dif)} a ${dif > 0 ? "mais" : "menos"}` }));
      b.setAttribute("aria-pressed", false);
      // o mouse já abre a linha ao passar; o primeiro clique confirma e o segundo fecha
      let soPassou = false;
      b.addEventListener("click", () => {
        comparar(estado.comparar?.nome === i.nome && !soPassou ? null : i);
        soPassou = false;
      });
      b.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") { soPassou = true; comparar(i); } });
      return novo("li", {}, b);
    }));
    primeira = vistos[0] ?? null;
  }
  let primeira = null;
  function fila(dif) {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const total = Math.min(Math.abs(dif), 14);
    s.setAttribute("viewBox", `0 0 ${14 * 14} 34`);
    s.setAttribute("aria-hidden", "true");
    s.setAttribute("class", `fila ${dif > 0 ? "sobe" : "desce"}`);
    const base = { altura: 76, ombro: 13.5, quadril: 9.4, cabelo: "curto", roupa: "calca" };
    for (let k = 0; k < total; k++) pessoa(s, base, 7 + k * 14, 33, 0.44);
    return s;
  }
  function comparar(item) {
    estado.comparar = item;
    estado.leitura = "classico";
    estado.dia = 28;
    [...$("efeitos").querySelectorAll("button")].forEach((b) => b.setAttribute("aria-pressed", b.querySelector(".nome").textContent === item?.nome));
    assentar();
    desenharTira();
    mostrar();
  }

  // Ligações
  $("form").addEventListener("input", mudou);
  $("form").addEventListener("submit", (e) => e.preventDefault());
  for (const nome of LEITURAS) {
    $(`b-${nome}`).addEventListener("click", () => {
      tocada = true;
      parar();
      Object.assign(estado, { leitura: nome, comparar: null, dia: 28 });
      refazer();
    });
  }
  $("dia").addEventListener("input", () => {
    tocada = true;
    Object.assign(estado, { dia: Number($("dia").value), comparar: null });
    assentar();
    mostrar();
  });
  $("passar").addEventListener("click", () => {
    tocada = true;
    if (!passando) { passarOsDias(); return; }
    parar();
    mostrar();
  });
  // Ao chegar no capítulo 2, a maior diferença já aparece entre as 100 pessoas; na volta, a contagem.
  new IntersectionObserver(([v]) => {
    if (v.isIntersecting && !estado.comparar && primeira && !(passando && tocada)) comparar(primeira);
    else if (!v.isIntersecting && estado.comparar && v.boundingClientRect.top > 0) comparar(null);
  }, { rootMargin: "0px 0px -35% 0px" }).observe($("efeitos"));

  preencher(fixas);
  refazer();
  aoMudarLargura(() => { desenharTira(); mostrar(); });

  // Abertura: o traço desenha as pessoas e os 28 dias passam uma vez.
  if (!parado.matches && scrollY < 200) {
    estado.dia = 0;
    mostrar();
    $("multidao").classList.add("desenhando");
    setTimeout(() => { if (!tocada && !estado.comparar) passarOsDias(); }, 1800);
    setTimeout(() => $("multidao").classList.remove("desenhando"), 2200);
  }
}
