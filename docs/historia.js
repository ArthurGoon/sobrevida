// A história em cinco cenas, no mesmo palco: a rolagem escolhe a cena, a câmera e a luz fazem a passagem.
import { Cena, espalhar, plateia, trocarSexo } from "./cena.js";
import { $, TETO, levar, novo, numero, parado, sinal, svg } from "./comum.js";
import { CAMPOS, criarContas, lista, montarFormulario, nomeNaFrase } from "./respostas.js";

const mortes = (n) => `${n} ${n === 1 ? "morte" : "mortes"}`;
const inteiro = (risco) => Math.round(Math.min(risco, TETO * 100));
const contagem = (risco) => (risco > TETO * 100 ? "80+" : risco < 1 ? "<1" : numero(risco));

// O que se tira da mulher da segunda cena, e onde cada coisa fica no corpo (em centésimos da altura)
const ITENS = [
  { nome: "72 anos", trocado: "62 anos", anos: 10, x: 3, y: 93 },
  { nome: "Doença do coração", campo: "CARDIOPATI", x: 4.6, y: 73 },
  { nome: "Falta de ar", campo: "DISPNEIA", x: 2, y: 65 },
  { nome: "Oxigênio baixo", campo: "SATURACAO", x: 12, y: 44 },
];

const BASE_DUPLA = { sex: 2, n_doses: 2, covid_vax: 1, VACINA: 2, days_sym: 4 };
const DUPLAS = [
  [{ age: 76, sex: 2, tem: ["CARDIOPATI", "TOSSE", "FEBRE"] }, { age: 58, sex: 1, tem: ["HEPATICA", "SATURACAO", "DISPNEIA"] }],
  [{ age: 70, sex: 1, tem: ["PNEUMOPATI", "DISPNEIA", "SATURACAO"] }, { age: 88, sex: 2, tem: ["NEUROLOGIC"] }],
  [{ age: 81, sex: 1, tem: ["RENAL", "DISPNEIA"] }, { age: 58, sex: 2, tem: ["HEPATICA", "SATURACAO", "DISPNEIA"] }],
  [{ age: 67, sex: 1, tem: ["DIABETES", "TOSSE"] }, { age: 49, sex: 2, tem: ["IMUNODEPRE", "SATURACAO"] }],
];

export function iniciar(d) {
  const base = d.exemplos[0].respostas;
  const contas = criarContas(d);
  const inicial = contas.classico(base);
  const estreita = () => innerWidth < 560 || (innerWidth < 760 && innerHeight >= 500);
  const deitada = () => !estreita() && innerHeight < 500; // celular deitado

  // O saguão e as 100 pessoas
  const montagem = estreita()
    ? { fileiras: [6, 7, 7, 8, 9, 9, 10, 10, 11, 11, 12], largura: 5.6, z0: 8.4, passo: 1.085 }
    : { fileiras: [11, 12, 12, 13, 13, 13, 13, 13], largura: 9.7, z0: 7, passo: 1.13 };
  const gente = plateia({ ...montagem, sexo: 2 });
  const ela = gente[Math.floor(montagem.fileiras[0] / 2)];
  const ordem = espalhar(gente, ela);
  const dois = [0, 1].map((k) => ({ ...plateia({ fileiras: [1], largura: 1, z0: 3, passo: 1 })[0], roupa: k ? 4 : 5, calca: 1, pele: k ? 3 : 1, some: 0, alvoSome: 0 }));
  // No celular o texto tem altura fixa: a multidão ocupa o que sobra entre o título e o controle
  const sobra = (frente, fundo, f) => {
    const [zf, h] = [montagem.z0 * montagem.passo ** (montagem.fileiras.length - 1), $("palco").clientHeight];
    const desce = (frente - fundo) / (1 / montagem.z0 - 1 / zf);
    return { cx: 0.5, hor: (frente - desce / montagem.z0) / h, f, H: desce / (f * h) };
  };
  const lentes = () => {
    if (!estreita()) {
      const alto = { cx: 0.7, hor: 0.085, f: 0.68, H: 9 };
      const baixo = { cx: 0.62, hor: 0.34, f: 1, H: 1.75 };
      return { alto, baixo, dupla: deitada() ? { cx: 0.62, hor: 0.29, f: 0.86, H: 1.75 } : baixo, virada: alto, porta: { cx: 0.5, hor: 0.27, f: 1, H: 2.9 } };
    }
    const h = innerHeight;
    const baixinha = h < 720;
    return {
      alto: baixinha ? sobra(h - 224, 292, 0.55) : sobra(h - 262, 371, 0.6),
      baixo: { cx: 0.5, hor: 0.455, f: 0.92, H: 1.85 }, dupla: { cx: 0.5, hor: 0.36, f: 0.92, H: 1.85 },
      virada: baixinha ? sobra(h - 160, 352, 0.55) : sobra(h - 193, 443, 0.6), porta: { cx: 0.5, hor: 0.34, f: 0.62, H: 3.7 },
    };
  };
  const porta = estreita() ? { x: 0.3, z: 22, largura: 5, altura: 4 } : { x: 0.6, z: 19, largura: 5.4, altura: 4.2 };
  const palco = new Cena($("palco"), { pessoas: [...gente, ...dois], porta, lente: lentes().alto });
  Object.assign(palco, { pertoZ: montagem.z0, longeZ: porta.z - 2.5, nevoa: 0.42 });

  if (estreita()) { // a multidão usa a largura da tela
    const { f } = lentes().alto;
    const abre = (0.88 * innerWidth * montagem.z0) / (f * $("palco").clientHeight * montagem.largura);
    gente.forEach((p) => { p.x = p.casaX *= abre; });
  } else { // em tela mais quadrada a multidão se junta, para não passar por trás do texto
    const junta = Math.min(1, innerWidth / $("palco").clientHeight / 1.6);
    gente.forEach((p) => { p.x = p.casaX *= junta; });
  }

  const contar = (n) => ordem.forEach((p, i) => { p.alvoK = i < n ? 1 : 0; });
  const envelhecer = (idade) => gente.forEach((p) => { p.alvoIdade = Math.max(18, idade + (p.sorte - 0.5) * 7); });
  const vestir = (sexo) => gente.forEach((p) => trocarSexo(p, sexo));
  let atual = -1;
  let tarefas = [];
  const depois = (ms, faca) => tarefas.push(setTimeout(faca, parado.matches ? 0 : ms));

  // Cena 1: a idade
  let tocou = false;
  let demonstrando = false;
  let pararDemonstracao = () => {};
  let pararDias = () => {};
  let chegou = false;
  const form = montarFormulario(base, () => { tocar(); refazer(true); });
  let antes = { idade: base.age, risco: inicial, r: base };
  function escreverPerfil(r) {
    const tem = CAMPOS.filter((c) => r[c] === 1).map(nomeNaFrase);
    $("perfil").textContent = `${r.sex === 2 ? "Mulher" : "Homem"} de ${r.age} anos${tem.length ? `, com ${lista(tem)}` : ""}.`;
    $("v-days_sym").textContent = r.days_sym === 1 ? "1 dia" : `${r.days_sym} dias`;
  }
  const diferenca = (de, para) => {
    const n = inteiro(para) - inteiro(de);
    return n ? `${mortes(Math.abs(n))} a ${n > 0 ? "mais" : "menos"}` : "a conta não muda";
  };
  // O que houve com todos os internados daquela idade, para comparar com a previsão
  function vistoAos(r) {
    const idade = r.age;
    const i = d.idades.findLastIndex((g) => g.de <= idade);
    const [grupo, seguinte] = [d.idades[i], d.idades[i + 1]];
    const quem = seguinte ? `${grupo.de} a ${seguinte.de - 1} anos` : `${grupo.de} anos ou mais`;
    const outra = JSON.stringify({ ...r, age: base.age }) !== JSON.stringify(base);
    return ["Em 2023 e 2024, morreram ", novo("b", {}, `${numero(grupo.mortes * 100)} em cada 100`), ` de todos os internados de ${quem}.`,
      ...(outra ? [novo("span", { className: "so-larga" }, " A previsão vale só para quem você montou.")] : [])];
  }
  function refazer(porOpcao = false) {
    const r = form.ler();
    const risco = contas.classico(r);
    $("n-idade").textContent = $("n-form").textContent = contagem(risco);
    $("n-idade").classList.toggle("longo", contagem(risco).length > 2);
    $("v-age").textContent = `${r.age} anos`;
    $("age").setAttribute("aria-valuetext", `${r.age} anos: ${contagem(risco)} mortes em cada 100`);
    if (porOpcao) $("mudou").textContent = diferenca(antes.risco, risco);
    else {
      const anos = r.age - antes.idade;
      $("mudou").textContent = anos ? `${numero(Math.abs(anos))} ${Math.abs(anos) === 1 ? "ano" : "anos"} a ${anos > 0 ? "mais" : "menos"}: ${diferenca(antes.risco, risco)}` : `aos ${r.age} anos`;
    }
    $("real").replaceChildren(...vistoAos(r));
    if (r.sex !== antes.r.sex) vestir(r.sex);
    if (porOpcao) antes = { idade: r.age, risco, r };
    escreverPerfil(r);
    desenharTraco(r);
    if (atual === 0) { contar(inteiro(risco)); envelhecer(r.age); palco.pedir(); }
  }
  // O controle é o traço do monitor: a altura da linha são as mortes previstas em cada idade
  let chaveTraco = "";
  function desenharTraco(r) {
    const s = $("traco");
    const w = s.clientWidth;
    const h = s.clientHeight;
    if (!w) return;
    const x = (idade) => 22 + ((idade - 18) / 82) * (w - 44);
    const teto = Math.max(45, contas.classico({ ...r, age: 100 }));
    const y = (risco) => h - 30 - (risco / teto) * (h - (h < 100 ? 56 : 78));
    const chave = `${w}${h}${JSON.stringify({ ...r, age: 0 })}`;
    if (chave !== chaveTraco) {
      chaveTraco = chave;
      const pontos = Array.from({ length: 42 }, (_, i) => { const a = 18 + i * 2; return `${x(a).toFixed(1)} ${y(contas.classico({ ...r, age: a })).toFixed(1)}`; });
      s.replaceChildren();
      s.setAttribute("viewBox", `0 0 ${w} ${h}`);
      const g = svg(s, "g", { class: "grade" });
      for (let i = 0; i <= w / 11; i++) svg(g, "line", { x1: i * 11 + 0.5, x2: i * 11 + 0.5, y1: 0, y2: h, class: i % 5 ? "" : "forte" });
      for (let i = 0; i <= h / 11; i++) svg(g, "line", { y1: i * 11 + 0.5, y2: i * 11 + 0.5, x1: 0, x2: w, class: i % 5 ? "" : "forte" });
      svg(s, "text", { x: 10, y: h - 9 }, "18 anos");
      svg(s, "text", { x: w - 10, y: h - 9, "text-anchor": "end" }, "100 anos");
      svg(s, "path", { d: `M${pontos.join("L")}`, class: "linha" });
      svg(s, "path", { d: `M${pontos.join("L")}`, class: "feito", pathLength: 82 });
      svg(s, "path", { d: `M${pontos.join("L")}`, class: "pulso", pathLength: 82 });
    }
    const [px, py] = [x(r.age), y(contas.classico(r))];
    s.style.setProperty("--ate", r.age - 18);
    $("puxador").style.transform = `translate(${px}px,${py}px)`;
    $("puxador").dataset.lado = r.age > 82 ? "esquerda" : r.age < 34 ? "direita" : "";
  }
  function tocar() {
    if (tocou) return;
    tocou = true;
    pararDemonstracao();
    pararDias();
    if (demonstrando) $("age").value = base.age; // a demonstração não deixa rastro
    $("ate").textContent = "mortes previstas em 28 dias";
    refazer();
    $("comando").classList.remove("convida");
  }
  $("age").addEventListener("pointerdown", () => { tocar(); const r = form.ler(); antes = { idade: r.age, risco: contas.classico(r), r }; });
  $("age").addEventListener("keydown", tocar);
  $("age").addEventListener("input", () => { demonstrando = false; tocar(); refazer(); });
  $("voltar-perfil").addEventListener("click", () => { form.preencher(base); refazer(true); refazer(); });
  $("fechar-opcoes").addEventListener("click", () => { $("opcoes").open = false; $("opcoes").querySelector("summary").focus(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $("opcoes").open) { $("opcoes").open = false; $("opcoes").querySelector("summary").focus(); } });
  document.addEventListener("pointerdown", (e) => { if ($("opcoes").open && !$("opcoes").contains(e.target) && e.target !== $("age")) $("opcoes").open = false; });
  $("opcoes").addEventListener("toggle", () => {
    if (!$("opcoes").open) return;
    tocar();
    const espaco = $("opcoes").querySelector("summary").getBoundingClientRect().top;
    $("form").style.maxHeight = `${Math.max(260, espaco - (estreita() ? 60 : 78))}px`; // cabe entre o topo e o botão
  });

  // Os 28 dias passam com o sol: a sombra gira e a conta sobe dia a dia
  function passarOsDias(fim) {
    const curva = contas.curva(base);
    palco.sol = palco.alvoSol = -0.8;
    let visto = -1;
    pararDias = levar(0, 1, 2300, (t) => {
      const dia = Math.min(28, Math.max(1, Math.round((1 - (1 - t) ** (1 / 3)) * 28)));
      palco.alvoSol = -0.8 + (dia / 28) * 1.15;
      if (dia !== visto) {
        visto = dia;
        const risco = curva[dia - 1] * 100;
        $("n-idade").textContent = numero(risco);
        $("ate").textContent = dia < 28 ? `mortes previstas até o dia ${dia}` : "mortes previstas em 28 dias";
        contar(Math.round(risco));
      }
      palco.pedir();
    }, () => { refazer(); fim(); });
  }
  // Uma vez, sem palavras: a idade sobe, a multidão responde, a idade volta
  function demonstrar() {
    if (tocou || parado.matches || atual !== 0) return;
    $("comando").classList.add("convida");
    demonstrando = true;
    const mexer = (v) => { $("age").value = Math.round(v); refazer(); };
    const voltar = () => { pararDemonstracao = levar(88, base.age, 1100, mexer, () => { demonstrando = false; }); };
    pararDemonstracao = levar(base.age, 88, 1500, mexer, () => {
      const espera = setTimeout(voltar, 1300);
      pararDemonstracao = () => clearTimeout(espera);
    });
  }

  // Cena 2: o que mais pesa
  const pesoDe = (item) => contas.classico({ ...base, age: base.age - (item?.anos ?? 0), ...(item?.campo && { [item.campo]: 2 }) });
  let tirado = null;
  const botoes = ITENS.map((item) => {
    const b = novo("button", { type: "button", className: item.trocado ? "item troca" : "item" }, novo("span", { textContent: item.nome }), novo("b", {}));
    b.setAttribute("aria-pressed", false);
    b.addEventListener("click", () => tirar(tirado === item ? null : item));
    $("itens").append(b);
    return b;
  });
  let pararPeso = () => {};
  let pesoVisto = inicial;
  function tirar(item) {
    tirado = item;
    const risco = pesoDe(item);
    botoes.forEach((b, i) => {
      b.setAttribute("aria-pressed", ITENS[i] === item);
      if (ITENS[i].trocado) b.querySelector("span").textContent = ITENS[i] === item ? ITENS[i].trocado : ITENS[i].nome;
      if (ITENS[i] === item) { const n = inteiro(risco) - inteiro(inicial); b.querySelector("b").textContent = n ? sinal(n) : "igual"; }
    });
    $("mudou-peso").textContent = item ? diferenca(inicial, risco) : "";
    pararPeso();
    pararPeso = levar(pesoVisto, risco, 500, (v) => { pesoVisto = v; $("n-peso").textContent = numero(v); });
    if (atual === 1) { contar(inteiro(risco)); ela.alvoK = 0; ela.alvoIdade = base.age - (item?.anos ?? 0) * 1.6; palco.pedir(); }
  }
  // Fios entre o corpo dela e cada item
  const lugarDela = () => (estreita() ? [0.02, 5.6] : [-0.12, 3.3]);
  function ligar() {
    const s = $("fios");
    s.replaceChildren();
    if (estreita()) return;
    const caixa = s.getBoundingClientRect();
    const [x, z] = lugarDela();
    const lente = lentes().baixo;
    const alto = 1.72 * ela.altura * 0.978;
    botoes.forEach((b, i) => {
      const r = b.getBoundingClientRect();
      const { x: px, y: py } = ITENS[i];
      const [cx, cy] = palco.ponto(x + (px * alto) / 100, z, (py * alto) / 100, lente);
      const [bx, by] = [r.left - caixa.left, r.bottom - caixa.top];
      svg(s, "path", { d: `M${cx} ${cy}L${bx - 40} ${by}H${r.right - caixa.left}`, class: "fio" });
      svg(s, "circle", { cx, cy, r: 5 });
    });
  }

  // Cena 3: a dupla
  const nada = Object.fromEntries(CAMPOS.map((c) => [c, 2]));
  const paciente = ({ tem, ...resto }) => ({ ...base, ...nada, ...BASE_DUPLA, ...resto, ...Object.fromEntries(tem.map((c) => [c, 1])) });
  const lados = [$("lado-0"), $("lado-1")];
  const lugares = () => (estreita() ? [-1, 1].map((l) => [(l * 0.245 * innerWidth * 5.1) / (0.92 * $("palco").clientHeight), 5.1]) : deitada() ? [[-1.2, 3.5], [1.4, 3.5]] : [[-0.42, 3.5], [1.18, 3.5]]);
  let vez = 0;
  let apontou = false;
  function montarDupla() {
    apontou = false;
    $("placar").classList.remove("aparece");
    $("t2").textContent = "Quem corre mais risco?";
    $("duelo-frase").textContent = "Dois pacientes fictícios. Toque em um deles.";
    DUPLAS[vez].forEach((ficha, k) => {
      const p = dois[k];
      trocarSexo(p, ficha.sex);
      Object.assign(p, { idade: ficha.age, alvoIdade: ficha.age, k: 0, alvoK: 0, folhas: null, bengala: ficha.age > 80 });
      const nomes = lista(ficha.tem.map(nomeNaFrase));
      lados[k].querySelector(".quem").textContent = `${ficha.sex === 2 ? "Mulher" : "Homem"}, ${ficha.age} anos`;
      lados[k].querySelector(".tem").textContent = nomes[0].toUpperCase() + nomes.slice(1);
      lados[k].disabled = false;
      $(`votos-${k}`).replaceChildren();
      palco.focos[k].alvo = 0.72;
    });
    palco.pedir();
  }
  function apontar(k) {
    if (apontou) return;
    apontou = true;
    const riscos = DUPLAS[vez].map((f) => { const r = paciente(f); return [contas.classico(r), contas.rede(r)]; });
    const escolhas = [0, 1].map((m) => (riscos[0][m] > riscos[1][m] ? 0 : 1));
    lados.forEach((b) => { b.disabled = true; });
    [["voce", "Sua escolha", k], ["classico", "Estatística clássica", escolhas[0]], ["rede", "Rede neural", escolhas[1]]].forEach(([classe, nome, lado], i) => {
      const v = novo("span", { className: classe, textContent: nome });
      v.style.setProperty("--i", i);
      $(`votos-${lado}`).append(v);
    });
    const juntos = escolhas[0] === escolhas[1];
    depois(1100, () => {
      palco.focos.forEach((f, i) => { f.alvo = juntos ? (i === escolhas[0] ? 1 : 0.35) : 0.72; });
      palco.pedir();
      $("duelo-frase").textContent = !juntos ? "Os dois modelos discordam nesta dupla." : escolhas[0] === k ? "Os dois modelos escolhem a mesma pessoa que você." : "Os dois modelos escolhem a outra pessoa.";
      $("t2").textContent = "Rede neural e estatística clássica acertam igual";
      $("placar").classList.add("aparece");
    });
  }
  lados.forEach((b, k) => b.addEventListener("click", () => apontar(k)));
  $("outra").addEventListener("click", () => { vez = (vez + 1) % DUPLAS.length; montarDupla(); lados[0].focus({ preventScroll: true }); });
  function ajustarDupla() {
    const lente = lentes().dupla;
    lugares().forEach(([x, z], k) => {
      const [cx, y] = palco.ponto(x, z, 0, lente);
      const [, topo] = palco.ponto(x, z, 1.8, lente);
      Object.assign(lados[k].style, { left: `${cx}px`, top: `${topo}px`, height: `${y - topo}px` });
    });
  }

  // Cena 4: a previsão que envelheceu
  const media = (periodo, qual) => (d.periodos[periodo].grupos.reduce((s, g) => s + g[qual], 0) / d.periodos[periodo].grupos.length) * 100;
  const [previa, aconteceu, preveAgora] = [media(1, 0), media(1, 1), media(2, 0)].map(Math.round);
  let novoTreino = false;
  function mostrarTreino(ms = 700) {
    const n = novoTreino ? preveAgora : previa;
    const excesso = n - aconteceu;
    $("atualizar").setAttribute("aria-pressed", novoTreino);
    $("atualizar").textContent = novoTreino ? "Voltar aos dados antigos" : "Atualizar os dados";
    $("t3").textContent = novoTreino ? "Com dados recentes, a previsão volta ao lugar" : "A mortalidade caiu, e o modelo não ficou sabendo";
    $("tempo-frase").textContent = novoTreino ? "É o mesmo modelo, agora treinado com 2023 e 2024." : "A estatística clássica de 2020 e 2021 previu mortes demais em 2023 e 2024.";
    levar(Number($("n-previa").textContent), n, ms, (v) => { $("n-previa").textContent = numero(v); });
    $("sobra").querySelector("span").textContent = `${excesso === 1 ? "1 morte prevista" : `${excesso} mortes previstas`} a mais`;
    luz(novoTreino ? "manha" : "velha");
    palco.alvoSol = novoTreino ? 0.1 : 0.95;
    contar(n);
    depois(ms + 500, () => {
      ordem.forEach((p, i) => { p.marca = i >= aconteceu && i < n; if (p.marca) p.alvoK = 0; });
      $("sobra").classList.add("aparece");
      palco.pedir();
    });
    palco.pedir();
  }
  $("atualizar").addEventListener("click", () => { novoTreino = !novoTreino; largar(); $("sobra").classList.remove("aparece"); ordem.forEach((p) => { p.marca = false; }); mostrarTreino(); });

  // Cena 5: o ganho de cada troca, em gente: uma pessoa por acerto a mais em 1.000 duplas
  const ganhos = ["rede", "recente"].map((nome) => {
    const [n, de, ate] = d.ganhos.find((g) => g.nome === nome).ganho.map((g) => Math.round(g * 1000));
    const e = $(`ganho-${nome}`);
    e.querySelector("b").textContent = sinal(n);
    e.querySelector("span").textContent = `margem de erro: ${sinal(de).replace("+", "")} a ${ate}`;
    return n;
  });
  function juntarGanhos() {
    const h = $("palco").clientHeight;
    const lente = lentes().porta;
    const [colunas, vao, z0] = estreita() ? [5, 0.5, 6.4] : [7, 0.66, 6.3];
    const meio = (parte, z) => ((parte - lente.cx) * innerWidth * z) / (lente.f * h);
    const centros = estreita() ? [0.17, 0.65] : [0.17, 0.69];
    let k = 0;
    gente.forEach((p) => { p.alvoSome = 0; p.alvoK = 0; p.marca = false; });
    ganhos.forEach((n, g) => {
      for (let i = 0; i < n; i++) {
        const p = gente[k++];
        const r = Math.floor(i / colunas);
        const naFila = Math.min(colunas, n - r * colunas);
        const z = z0 + r * 0.85;
        const x = meio(centros[g], z0) + ((i % colunas) - (naFila - 1) / 2) * vao + (r % 2 ? 0.16 : -0.16) + (p.sorte - 0.5) * 0.12;
        p.alvoSome = 1;
        palco.levar(p, x, z, 1500);
      }
    });
  }

  // A passagem de uma cena para outra
  function luz(nome) { document.body.dataset.luz = nome; palco.iluminar(nome, 1100); }
  function largar() { tarefas.forEach(clearTimeout); tarefas = []; }
  // "aperto" e "lado" juntam a multidão quando a câmera desce, para ninguém ficar atrás do texto
  function voltarMultidao(mostrar = true, aperto = 1, lado = 0) {
    gente.forEach((p) => {
      const x = p.casaX * aperto + (lado * p.casaZ) / montagem.z0;
      p.alvoSome = mostrar ? 1 : 0; p.marca = false;
      if (p.x !== x || p.z !== p.casaZ || p.caminho) palco.levar(p, x, p.casaZ, 1200);
    });
    dois.forEach((p) => { p.alvoSome = 0; });
    palco.focos.forEach((f) => { f.alvo = 0; });
  }
  palco.focos = [0, 1].map(() => ({ x: 0, z: 3.5, forca: 0, alvo: 0 }));
  const cenas = [
    () => {
      luz("manha"); palco.enquadrar(lentes().alto); palco.alvoSol = 0.35; voltarMultidao();
      if (chegou) { vestir(form.ler().sex); refazer(); return; }
      chegou = true;
      if (parado.matches) { palco.sol = 0.35; refazer(); return; }
      $("n-idade").textContent = "0";
      palco.entrar();
      depois(900, () => passarOsDias(() => depois(900, demonstrar)));
    },
    () => {
      luz("manha"); palco.enquadrar(lentes().baixo); palco.alvoSol = 0.5; estreita() ? voltarMultidao() : voltarMultidao(true, 0.43, -0.4); vestir(2); envelhecer(base.age);
      Object.assign(ela, { alvoK: 0, bengala: false });
      palco.levar(ela, ...lugarDela(), 1500);
      tirar(tirado);
    },
    () => {
      luz("noite"); palco.enquadrar(lentes().dupla); palco.alvoSol = 0;
      voltarMultidao(false);
      dois.forEach((p, k) => {
        const [x, z] = lugares()[k];
        Object.assign(palco.focos[k], { x, z, alvo: 0.72 });
        p.alvoSome = 1;
        p.x = x + (k ? 0.5 : -0.5); p.z = z + 1.6;
        palco.levar(p, x, z, 1300);
      });
      montarDupla();
    },
    () => {
      palco.enquadrar(lentes().virada); voltarMultidao();
      gente.forEach((p) => { trocarSexo(p, p.sorteTipo < 0.52 ? 1 : 2); p.alvoIdade = 24 + p.sorte * 66; });
      $("sobra").classList.remove("aparece");
      mostrarTreino(900);
    },
    () => { luz("manha"); palco.enquadrar(lentes().porta, 1500); palco.alvoSol = 0.3; voltarMultidao(false); juntarGanhos(); },
  ];
  function irPara(n) {
    if (n === atual) return;
    if (atual === 0) { pararDemonstracao(); if (!tocou && chegou) { pararDias(); $("ate").textContent = "mortes previstas em 28 dias"; $("age").value = base.age; demonstrando = false; refazer(); $("comando").classList.remove("convida"); } $("opcoes").open = false; }
    atual = n;
    largar();
    cenas[n]();
    document.querySelectorAll(".cena").forEach((s, i) => s.classList.toggle("ativa", i === n));
    palco.pedir();
  }
  const secoes = [...document.querySelectorAll(".cena")];
  const escolher = () => {
    // no fim da página, o palco sobe junto com a última cena
    const sobe = Math.min(0, secoes.at(-1).getBoundingClientRect().top);
    $("palco").style.transform = sobe ? `translateY(${sobe}px)` : "";
    const meio = innerHeight * 0.5;
    irPara(Math.max(0, secoes.findLastIndex((s) => s.getBoundingClientRect().top < meio)));
  };
  let medida = [0, 0];
  const medir = () => {
    const c = $("palco");
    const nova = [c.clientWidth, c.clientHeight];
    if (nova.join() === medida.join()) return;
    medida = nova;
    palco.medir(...nova);
    if (!palco.viagem && atual >= 0) { palco.lente = { ...lentes()[["alto", "baixo", "dupla", "virada", "porta"][atual]] }; }
    ajustarDupla();
    if (atual === 4) juntarGanhos();
    chaveTraco = "";
    desenharTraco(form.ler());
    ligar();
  };
  addEventListener("scroll", escolher, { passive: true });
  new ResizeObserver(medir).observe($("palco"));
  medir();
  gente.forEach((p) => { p.idade = p.alvoIdade = base.age + (p.sorte - 0.5) * 7; });
  montarDupla();
  refazer();
  escolher();
}
