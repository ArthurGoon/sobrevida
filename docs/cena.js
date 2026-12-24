// O palco da página: um saguão visto do alto, com luz entrando pela porta e pessoas em profundidade.
// Quem o modelo conta entre as mortes perde o corpo e a sombra e fica só no contorno.
// Aqui só há desenho. Nenhum número do estudo mora neste arquivo.
import { parado } from "./comum.js";

const mistura = (a, b, t) => a + (b - a) * t;
const limite = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const suave = (t) => t * t * (3 - 2 * t);
const cor = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const entre = (a, b, t) => a.map((v, i) => mistura(v, b[i], t));
const rgb = (c, a = 1) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

// Luzes do dia. Cada uma muda parede, piso, claridade da porta e tinta das pessoas.
export const LUZES = {
  manha: {
    alto: cor("#eecdc8"), parede: cor("#fbe7df"), chao: cor("#f7dcd5"), perto: cor("#eebfba"), linha: cor("#cf8a8c"),
    porta: cor("#fffdf6"), brilho: cor("#fff3df"), sombra: cor("#6d2036"), forca: 0.34, nevoa: cor("#f3d3cc"),
    papel: cor("#fffaf5"), traco: cor("#842444"), escuro: 0, clarao: 1, beira: cor("#fff4e6"),
  },
  velha: {
    alto: cor("#c79a5e"), parede: cor("#e6c48c"), chao: cor("#dcb377"), perto: cor("#b98647"), linha: cor("#9a6a34"),
    porta: cor("#fff0c4"), brilho: cor("#ffd98c"), sombra: cor("#4b260f"), forca: 0.46, nevoa: cor("#d9b17a"),
    papel: cor("#fbeccb"), traco: cor("#5e1c22"), escuro: 0.12, clarao: 1, beira: cor("#ffe7ae"),
  },
  noite: {
    alto: cor("#1c0610"), parede: cor("#2b0a18"), chao: cor("#3a0f21"), perto: cor("#2a0916"), linha: cor("#7a3049"),
    porta: cor("#4a182b"), brilho: cor("#ffd2b8"), sombra: cor("#120309"), forca: 0.7, nevoa: cor("#3a0f21"), clarao: 0.1,
    papel: cor("#fdebec"), traco: cor("#f6bcc6"), escuro: 0, beira: cor("#ffe2cf"),
  },
};
function luzEntre(a, b, t) {
  if (t <= 0) return a;
  if (t >= 1) return b;
  return Object.fromEntries(Object.keys(a).map((k) => [k, Array.isArray(a[k]) ? entre(a[k], b[k], t) : mistura(a[k], b[k], t)]));
}

// Pessoas: altura em centésimos, y para cima. Oito tipos, repetidos com tons e alturas diferentes.
const TIPOS = {
  mulher: [
    { o: 11.4, q: 9.2, cabelo: "longo", roupa: "vestido" }, { o: 11.8, q: 9.4, cabelo: "chanel", roupa: "calca", aberta: 1 },
    { o: 11.2, q: 9, cabelo: "coque", roupa: "saia" }, { o: 12, q: 9.8, cabelo: "crespo", roupa: "calca" },
    { o: 11.6, q: 9.8, cabelo: "chanel", roupa: "vestido", aberta: 1 }, { o: 11.4, q: 9.2, cabelo: "longo", roupa: "calca" },
  ],
  homem: [
    { o: 13.4, q: 8.9, cabelo: "curto", roupa: "calca" }, { o: 13, q: 9, cabelo: "curto", roupa: "calca", aberta: 1 },
    { o: 13.8, q: 9.8, cabelo: "careca", roupa: "calca" }, { o: 12.8, q: 8.8, cabelo: "crespo", roupa: "calca", aberta: 1 },
  ],
};
const ROUPAS = ["#8c2c4a", "#5d2036", "#b4566a", "#6e4a50", "#a1424f", "#7d3b54", "#c98683", "#4c2433"].map(cor);
const CALCAS = ["#3d1524", "#4a2a33", "#2f1420", "#5b3540"].map(cor);
const PELES = ["#6b3a2e", "#8f5642", "#b67a5e", "#d09b7d", "#dcae93"].map(cor);
const CABELOS = ["#241016", "#35191a", "#4a2620"].map(cor);
const BRANCO = cor("#e9ded8");

// Junta meio caminho com o seu espelho, para o corpo ser simétrico.
function simetrico(passos) {
  const p = new Path2D();
  p.moveTo(...passos[0]);
  for (const c of passos.slice(1)) c.length === 2 ? p.lineTo(...c) : p.bezierCurveTo(...c);
  const fins = passos.map((c) => c.slice(-2));
  for (let i = passos.length - 1; i > 0; i--) {
    const c = passos[i];
    const [x, y] = fins[i - 1];
    if (c.length === 2) p.lineTo(-x, y);
    else p.bezierCurveTo(-c[2], c[3], -c[0], c[1], -x, y);
  }
  p.closePath();
  return p;
}
const espelho = (faca) => [1, -1].map((s) => faca((x) => s * x));

const guardados = new Map();
// As partes de um corpo parado, da mais funda para a da frente. "idade" vai de 0 (jovem) a 1 (80 ou mais).
function partes(tipo, idade) {
  const chave = `${tipo.o}${tipo.q}${tipo.cabelo}${tipo.roupa}${Math.round(idade * 12)}`;
  if (guardados.has(chave)) return guardados.get(chave);
  const e = Math.round(idade * 12) / 12;
  const { q, cabelo, roupa } = tipo;
  const o = tipo.o - 0.5 * e;
  const cintura = Math.max(q - 0.8, o - 3.9) + 1.3 * e;
  const ombro = 80 - 2.4 * e; // os ombros caem e a cabeça vem para a frente
  const topo = -4.6 * e;
  const barra = { vestido: 27, saia: 29, calca: 47 }[roupa];
  const aba = { vestido: q + 2.6, saia: q + 1.6, calca: q + 0.5 }[roupa];
  const tronco = simetrico([
    [0, ombro + 5], [2.7, ombro + 5], [3, ombro + 2.4, 5.4, ombro + 1.8, o - 3, ombro + 0.3 - e], [o - 0.9, ombro - 0.6 - e, o - 0.2, ombro - 3, o - 0.7, ombro - 7],
    [o - 1.4, 68, cintura + 0.2, 65, cintura, 60], [cintura, 56, q + 0.4, 54, q + 0.4, 50], [q + 0.8, 44, aba, barra + 8, aba, barra], [aba * 0.5, barra - 0.9, 0, barra - 0.9, 0, barra - 0.9],
  ]);
  const bracos = espelho((x) => {
    const p = new Path2D();
    p.moveTo(x(o - 4), ombro - 0.2 - e);
    p.bezierCurveTo(x(o - 0.4), ombro - 0.2 - e, x(o + 0.9), ombro - 3, x(o + 1.1), ombro - 8);
    p.bezierCurveTo(x(o + 1.7), 66, x(o + 2.6), 60, x(o + 2.2), 46.5);
    p.lineTo(x(o - 1.1), 46.2);
    p.bezierCurveTo(x(o - 1.2), 57, x(o - 2.2), 64, x(o - 3.6), ombro - 11);
    p.closePath();
    return p;
  });
  const maos = espelho((x) => { const p = new Path2D(); p.ellipse(x(o + 0.6), 43.6, 1.75, 3.7, 0, 0, 7); return p; });
  const yc = 92.6 + topo;
  const cabeca = new Path2D();
  cabeca.ellipse(0, yc, 4.9, 6.5, 0, 0, 7);
  const pescoco = simetrico([[0, yc - 3], [2.5, yc - 3], [2.4, ombro + 4], [3.2, ombro + 1.6], [0, ombro + 0.4]]);
  const atras = new Path2D(); // cabelo que passa por trás do pescoço
  const frente = new Path2D();
  const franja = (alto, lado, base) => {
    frente.moveTo(-lado, yc + base);
    frente.bezierCurveTo(-lado - 0.4, yc + 6, -3.4, yc + alto, 0, yc + alto);
    frente.bezierCurveTo(3.4, yc + alto, lado + 0.4, yc + 6, lado, yc + base);
    frente.bezierCurveTo(lado - 0.9, yc + 3.2, 2.6, yc + 4.3, -0.8, yc + 4.1);
    frente.bezierCurveTo(-3.2, yc + 3.9, -4.3, yc + 2.6, -lado, yc + base);
    frente.closePath();
  };
  if (cabelo === "curto") franja(7.7, 5.2, 0.6);
  if (cabelo === "careca") { frente.ellipse(-4.7, yc + 0.4, 0.6, 2.2, 0.15, 0, 7); frente.ellipse(4.7, yc + 0.4, 0.6, 2.2, -0.15, 0, 7); }
  if (cabelo === "longo") { atras.addPath(simetrico([[0, yc + 8], [5, yc + 8, 6.9, yc + 4, 6.7, yc - 2], [6.6, yc - 8, 7.6, yc - 11, 6.6, yc - 15], [3, yc - 16.4, 0, yc - 16, 0, yc - 16]])); franja(8, 5.9, -1.5); }
  if (cabelo === "chanel") { atras.addPath(simetrico([[0, yc + 8], [5.4, yc + 8, 7.2, yc + 3.4, 7, yc - 2.4], [7, yc - 5, 6.6, yc - 6.6, 5.4, yc - 7.4], [0, yc - 7.4]])); franja(8, 6, -1.8); }
  if (cabelo === "coque") { frente.ellipse(0, yc + 8.8, 3, 2.7, 0, 0, 7); franja(7.6, 5.2, 0); }
  if (cabelo === "crespo") { atras.ellipse(0, yc + 2.2, 7.6, 7.6, 0, 0, 7); franja(8.6, 6.2, 0); }
  const camisa = simetrico([[0, ombro + 3.4], [2.5, ombro + 3.4], [2.7, 66, 2.6, 58, 3.1, barra - 0.6], [0, barra - 0.6]]);
  const bengala = new Path2D();
  bengala.moveTo(o + 0.4, 46); bengala.bezierCurveTo(o + 1.4, 48.6, o + 4.4, 48.4, o + 4.4, 45); bengala.lineTo(o + 4.9, 0.4);
  const r = { tronco, bracos, maos, cabeca, pescoco, atras, frente, camisa, bengala, o, ombro, yc, barra };
  guardados.set(chave, r);
  return r;
}
// Uma perna, com o pé levantado de 0 a 1. De frente, o passo aparece como perna mais curta.
const pernasGuardadas = new Map();
function perna(q, fina, ergue) {
  const g = Math.round(ergue * 8);
  const chave = `${q}${fina}${g}`;
  if (!pernasGuardadas.has(chave)) {
    const alto = (y) => y + (g / 8) * 9 * (1 - y / 52);
    const p = new Path2D();
    const [fora, joelho, tornozelo, dentro] = fina ? [6.6, 6.1, 5.5, 2.6] : [q + 0.3, q - 0.7, q - 1.5, 1.4];
    p.moveTo(0.2, alto(50));
    p.lineTo(fora, alto(52));
    p.bezierCurveTo(fora, alto(42), joelho + 0.4, alto(34), joelho, alto(26));
    p.bezierCurveTo(joelho - 0.2, alto(18), tornozelo, alto(12), tornozelo, alto(3.4));
    p.lineTo(dentro + 1.1, alto(3.4));
    p.bezierCurveTo(dentro + 0.7, alto(14), dentro, alto(24), fina ? 1.8 : 0.5, alto(46));
    p.closePath();
    const pe = new Path2D();
    pe.ellipse((dentro + tornozelo) / 2 + 0.9, alto(2.1), 2.9, 2.2, 0, 0, 7);
    pernasGuardadas.set(chave, [p, pe]);
  }
  return pernasGuardadas.get(chave);
}

const BALDES = 12;
const folhaNova = (w, h) => Object.assign(document.createElement("canvas"), { width: Math.max(1, Math.ceil(w)), height: Math.max(1, Math.ceil(h)) });

// Grão de papel, para o degradê não mostrar faixas
let papel;
function grao() {
  if (papel) return papel;
  papel = folhaNova(160, 160);
  const c = papel.getContext("2d");
  const i = c.createImageData(160, 160);
  for (let k = 0; k < i.data.length; k += 4) {
    const v = Math.random();
    i.data[k] = i.data[k + 1] = i.data[k + 2] = v < 0.5 ? 60 : 255;
    i.data[k + 3] = Math.random() * 6;
  }
  c.putImageData(i, 0, 0);
  return papel;
}

export class Cena {
  constructor(tela, { luz = "manha", pessoas = [], porta = null, lente } = {}) {
    this.tela = tela;
    this.c = tela.getContext("2d");
    this.penumbra = document.createElement("canvas");
    this.p = this.penumbra.getContext("2d");
    this.pessoas = pessoas;
    this.porta = porta;
    this.focos = [];
    this.luz = this.luzAntes = luz;
    this.passagem = 1;
    this.sol = this.alvoSol = 0; // de -1 (sombra para um lado) a 1 (para o outro)
    this.lente = { ...lente };
    this.viagem = null;
    this.fundos = new Map();
    this.silhuetas = new Map();
    this.aoQuadro = () => {};
    this.visivel = true;
    this.ultimo = this.pedido = 0;
    new IntersectionObserver(([v]) => { this.visivel = v.isIntersecting; if (this.visivel) this.pedir(); }).observe(tela);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) this.pedir(); });
  }

  medir(w, h) {
    this.w = w; this.h = h;
    this.nitidez = Math.min(devicePixelRatio || 1, 2);
    this.tela.width = Math.round(w * this.nitidez);
    this.tela.height = Math.round(h * this.nitidez);
    this.penumbra.width = w;
    this.penumbra.height = h;
    this.p.imageSmoothingQuality = this.c.imageSmoothingQuality = "high";
    this.fundos.clear();
    for (const q of this.pessoas) q.folhas = null;
    this.pedir();
  }

  // Do saguão (metros) para a tela
  ponto(x, z, y = 0, { cx, hor, f, H } = this.lente) {
    return [cx * this.w + (f * this.h * x) / z, hor * this.h + (f * this.h * (H - y)) / z];
  }

  iluminar(nome, ms = 900) {
    if (nome === this.luz) return;
    this.luzAntes = this.passagem < 0.5 ? this.luzAntes : this.luz;
    this.luz = nome;
    this.passagem = parado.matches ? 1 : 0;
    this.duracaoLuz = ms;
    this.pedir();
  }
  // A câmera anda até outra lente
  enquadrar(lente, ms = 1300) {
    this.viagem = parado.matches || !ms ? null : { de: { ...this.lente }, para: lente, t: 0, ms };
    if (!this.viagem) { this.lente = { ...lente }; this.fundos.clear(); }
    this.pedir();
  }

  pedir() {
    if (!this.pedido && this.w) this.pedido = requestAnimationFrame((t) => { this.pedido = 0; this.quadro(t); });
  }

  // Um quadro. Parada, a cena não gasta nada.
  quadro(t) {
    // ao acordar de uma pausa conta um quadro; em aparelho lento conta o tempo que passou de verdade
    const dt = this.seguido ? Math.min(400, t - this.ultimo) : 16;
    this.ultimo = t;
    let mexe = false;
    if (this.passagem < 1) { this.passagem = Math.min(1, this.passagem + dt / this.duracaoLuz); mexe = true; }
    if (this.viagem) {
      const v = this.viagem;
      v.t = Math.min(1, v.t + dt / v.ms);
      const u = v.t < 0.5 ? 4 * v.t ** 3 : 1 - (2 - 2 * v.t) ** 3 / 2;
      for (const k of Object.keys(v.para)) this.lente[k] = mistura(v.de[k], v.para[k], u);
      if (v.t === 1) this.viagem = null;
      this.fundos.clear();
      mexe = true;
    }
    const pressa = parado.matches ? 1 : 1 - Math.exp(-dt / 260);
    if (Math.abs(this.sol - this.alvoSol) > 0.002) { this.sol += (this.alvoSol - this.sol) * pressa; mexe = true; }
    for (const f of this.focos) if (Math.abs(f.forca - f.alvo) > 0.005) { f.forca += (f.alvo - f.forca) * pressa; mexe = true; }
    for (const p of this.pessoas) mexe = this.mover(p, dt) || mexe;
    this.verba = performance.now() + 9; // tempo por quadro para refazer corpos que mudaram
    this.faltou = false;
    this.desenhar();
    this.aoQuadro();
    this.seguido = this.visivel && !document.hidden && (mexe || this.faltou);
    if (this.seguido) this.pedir();
  }

  mover(p, dt) {
    const chega = (a, b, tau, folga) => {
      if (parado.matches || Math.abs(b - a) < folga) return b;
      return a + (b - a) * (1 - Math.exp(-dt / tau));
    };
    const antes = p.k + p.idade * 7 + p.some * 3;
    p.k = chega(p.k, p.alvoK, 150, 0.01);
    p.idade = chega(p.idade, p.alvoIdade, 170, 0.2);
    p.some = chega(p.some, p.alvoSome, 240, 0.01);
    p.velho = limite((p.idade - 58) / 27);
    if (p.caminho) {
      const m = p.caminho;
      m.t += dt;
      if (m.t >= m.ms || parado.matches) { p.x = m.xf; p.z = m.zf; p.caminho = null; p.ritmo = 0; return true; }
      const u = limite(m.t / m.ms);
      const v = 1 - (1 - u) ** 1.7;
      p.z = mistura(m.xi[1], m.zf, v);
      p.x = mistura(m.xi[0], m.xf, suave(v));
      p.fase += dt * 0.0088;
      p.ritmo = limite((1 - u) * 5) * limite(m.t / 60);
      if (m.surge) p.some = Math.min(p.alvoSome, limite(m.t / 240));
      return true;
    }
    return antes !== p.k + p.idade * 7 + p.some * 3 || p.k !== p.alvoK || p.idade !== p.alvoIdade || p.some !== p.alvoSome;
  }

  // Leva alguém a outro lugar do saguão
  levar(p, x, z, ms = 1200) {
    if (parado.matches) { p.x = x; p.z = z; p.caminho = null; p.ritmo = 0; }
    else p.caminho = { t: 0, ms, xi: [p.x, p.z], xf: x, zf: z };
    this.pedir();
  }
  // Todos entram pela porta
  entrar(ms = 1900) {
    if (parado.matches) return;
    const fundo = this.porta.z - 0.3;
    this.pessoas.forEach((p, i) => {
      const longe = (fundo - p.casaZ) / fundo;
      p.caminho = {
        t: -((i * 37) % 100) * 4 + 420 * longe, ms: ms * (0.5 + longe * 0.75), surge: true,
        xi: [(((i * 53) % 100) / 100 - 0.5) * this.porta.largura * 0.8 + this.porta.x, fundo], xf: p.casaX, zf: p.casaZ,
      };
      p.some = 0; p.fase = i * 1.7;
    });
    this.pedir();
  }

  desenhar() {
    const { c, w, h, p } = this;
    const u = suave(this.passagem);
    this.L = luzEntre(LUZES[this.luzAntes], LUZES[this.luz], u);
    c.setTransform(1, 0, 0, 1, 0, 0);
    if (u < 1) c.drawImage(this.fundoDe(this.luzAntes), 0, 0, this.tela.width, this.tela.height);
    c.globalAlpha = u;
    c.drawImage(this.fundoDe(this.luz), 0, 0, this.tela.width, this.tela.height);
    c.globalAlpha = 1;
    c.setTransform(this.nitidez, 0, 0, this.nitidez, 0, 0);
    if (this.porta) this.facho(this.L);
    this.focos.forEach((f) => f.forca > 0.01 && this.foco(f, this.L));
    const ordem = this.pessoas.filter((q) => q.some > 0.01).sort((a, b) => b.z - a.z);
    // sombras em folha própria, para não escurecer onde se cruzam
    p.setTransform(1, 0, 0, 1, 0, 0);
    p.clearRect(0, 0, this.penumbra.width, this.penumbra.height);
    for (const q of ordem) this.sombra(p, q, this.L);
    c.globalAlpha = this.L.forca;
    c.drawImage(this.penumbra, 0, 0, w, h);
    c.globalAlpha = 1;
    for (const q of ordem) this.pessoa(c, q);
    c.setTransform(this.nitidez, 0, 0, this.nitidez, 0, 0);
  }

  // Parede, piso e porta ficam prontos em uma folha por luz
  fundoDe(nome) {
    if (this.fundos.has(nome)) return this.fundos.get(nome);
    const nz = this.viagem ? 1 : this.nitidez;
    const folha = folhaNova(this.w * nz, this.h * nz);
    const c = folha.getContext("2d");
    c.setTransform(nz, 0, 0, nz, 0, 0);
    this.pintarFundo(c, LUZES[nome]);
    this.fundos.set(nome, folha);
    return folha;
  }

  pintarFundo(c, L) {
    const { w, h } = this;
    const { hor, H, cx } = this.lente;
    const f = this.lente.f * h;
    const zp = this.porta?.z ?? 19;
    const rodape = hor * h + (f * H) / zp;
    let g = c.createLinearGradient(0, 0, 0, rodape);
    g.addColorStop(0, rgb(L.alto)); g.addColorStop(1, rgb(L.parede));
    c.fillStyle = g; c.fillRect(0, 0, w, rodape + 1);
    g = c.createLinearGradient(0, rodape, 0, h);
    g.addColorStop(0, rgb(L.chao)); g.addColorStop(1, rgb(L.perto));
    c.fillStyle = g; c.fillRect(0, rodape, w, h - rodape);

    // piso de papel milimetrado, em perspectiva
    const perto = Math.max(0.6, (f * H) / (h - hor * h) - 0.2);
    c.lineWidth = 1;
    const linhas = (passo, forca) => {
      c.beginPath();
      for (let z = Math.ceil(perto / passo) * passo; z < zp; z += passo) {
        const y = this.ponto(0, z)[1];
        c.moveTo(0, y); c.lineTo(w, y);
      }
      const alcance = (Math.max(cx, 1 - cx) * w * zp) / f + passo;
      for (let x = -Math.ceil(alcance / passo) * passo; x <= alcance; x += passo) {
        c.moveTo(...this.ponto(x, zp)); c.lineTo(...this.ponto(x, perto));
      }
      c.strokeStyle = rgb(L.linha, forca); c.stroke();
    };
    linhas(0.5, 0.13);
    linhas(2.5, 0.42);
    if (this.porta) this.pintarPorta(c, L, rodape, zp);
    c.fillStyle = c.createPattern(grao(), "repeat");
    c.fillRect(0, 0, w, h);
  }

  pintarPorta(c, L, rodape, zp) {
    const { largura: a, altura: b, x } = this.porta;
    const [x0] = this.ponto(x - a / 2, zp);
    const [x1, topo] = this.ponto(x + a / 2, zp, b);
    const [m, larg, alt] = [(x0 + x1) / 2, x1 - x0, rodape - topo];
    const raio = larg * 2.4;
    const y = rodape - alt * 0.45;
    const g = c.createRadialGradient(m, y, larg * 0.2, m, y, raio);
    g.addColorStop(0, rgb(L.brilho, 0.95 * L.clarao)); g.addColorStop(0.35, rgb(L.brilho, 0.42 * L.clarao)); g.addColorStop(1, rgb(L.brilho, 0));
    c.fillStyle = g; c.fillRect(m - raio, y - raio, raio * 2, raio * 2);
    c.fillStyle = rgb(L.porta); c.fillRect(x0, topo, larg, alt);
    // através do vidro, o dia lá fora
    const fora = c.createLinearGradient(0, topo, 0, rodape);
    fora.addColorStop(0, rgb(L.brilho, 0.9 * L.clarao)); fora.addColorStop(0.7, rgb(L.porta, 0));
    c.fillStyle = fora; c.fillRect(x0, topo, larg, alt);
    c.strokeStyle = rgb(entre(L.traco, L.parede, 0.35)); c.lineWidth = Math.max(1.5, larg / 90);
    c.beginPath(); c.rect(x0, topo, larg, alt);
    for (const k of [0.25, 0.5, 0.75]) { c.moveTo(x0 + larg * k, topo + alt * 0.2); c.lineTo(x0 + larg * k, rodape); }
    c.moveTo(x0, topo + alt * 0.2); c.lineTo(x1, topo + alt * 0.2); c.stroke();
    if (L.clarao < 0.5) return; // à noite a placa apaga
    c.font = `700 ${alt * 0.135}px Lato, sans-serif`;
    c.textAlign = "center"; c.textBaseline = "middle";
    c.fillStyle = rgb(entre(L.traco, L.parede, 0.15));
    c.fillText("HOSPITAL", m, topo + alt * 0.108);
  }

  // A luz da porta no chão, na direção do sol
  facho(L) {
    const { c } = this;
    const { largura: a, x, z } = this.porta;
    const fim = z * 0.34;
    const [x0, rodape] = this.ponto(x - a / 2, z);
    const [x1] = this.ponto(x + a / 2, z);
    const lado = this.sol * z * 0.3;
    const [ax, ay] = this.ponto(x + lado - a * 0.95, fim);
    const [bx] = this.ponto(x + lado + a * 0.95, fim);
    const g = c.createLinearGradient(0, rodape, 0, ay);
    g.addColorStop(0, rgb(L.brilho, 0.95 * L.clarao)); g.addColorStop(0.35, rgb(L.brilho, 0.5 * L.clarao)); g.addColorStop(1, rgb(L.brilho, 0));
    c.fillStyle = g; c.beginPath(); c.moveTo(x0, rodape); c.lineTo(x1, rodape); c.lineTo(bx, ay); c.lineTo(ax, ay); c.fill();
  }

  foco(foco, L) {
    const { c, h } = this;
    const [x, y] = this.ponto(foco.x, foco.z);
    const r = (this.lente.f * h * 0.95) / foco.z;
    const achata = Math.min(0.5, this.lente.H / foco.z);
    c.save(); c.translate(x, y); c.scale(1, achata);
    let g = c.createRadialGradient(0, 0, 0, 0, 0, r);
    g.addColorStop(0, rgb(L.brilho, 0.55 * foco.forca)); g.addColorStop(0.7, rgb(L.brilho, 0.3 * foco.forca)); g.addColorStop(1, rgb(L.brilho, 0));
    c.fillStyle = g; c.beginPath(); c.arc(0, 0, r, 0, 7); c.fill(); c.restore();
    // claridade larga em volta da pessoa, como a de uma luminária
    const alto = r * 1.5;
    g = c.createRadialGradient(x, y - alto * 0.55, 0, x, y - alto * 0.55, alto);
    g.addColorStop(0, rgb(L.brilho, 0.3 * foco.forca)); g.addColorStop(1, rgb(L.brilho, 0));
    c.fillStyle = g; c.fillRect(x - alto, y - alto * 1.6, alto * 2, alto * 2.1);
  }

  // Tamanho e balanço da pessoa neste quadro
  postura(q) {
    const s = (this.lente.f * this.h * 1.72 * q.altura * (1 - 0.045 * q.velho)) / q.z / 100;
    const [x, y] = this.ponto(q.x, q.z);
    const passo = Math.sin(q.fase);
    return { s, x: x + q.ritmo * passo * 0.5 * s, y: y - q.ritmo * Math.abs(passo) * 1.1 * s, chao: y, giro: q.ritmo * passo * 0.014, passo };
  }

  silhueta(q) {
    const chave = `${q.tipo.o}${q.tipo.cabelo}${q.tipo.roupa}${Math.round(q.velho * 4)}`;
    if (!this.silhuetas.has(chave)) {
      const folha = folhaNova(76, 224); // 2 pontos por centésimo de altura
      const c = folha.getContext("2d");
      c.setTransform(2, 0, 0, -2, 38, 216);
      c.fillStyle = "#4a1226";
      const f = partes(q.tipo, Math.round(q.velho * 4) / 4);
      for (const lado of [1, -1]) { c.save(); c.scale(lado, 1); c.fill(perna(q.tipo.q, q.tipo.roupa !== "calca", 0)[0]); c.restore(); }
      for (const d of [f.atras, f.tronco, ...f.bracos, ...f.maos, f.pescoco, f.cabeca, f.frente]) c.fill(d);
      this.silhuetas.set(chave, folha);
    }
    return this.silhuetas.get(chave);
  }

  sombra(p, q) {
    const forca = (1 - q.k) * q.some;
    if (forca < 0.02) return;
    const { s, x, chao } = this.postura(q);
    const desvio = this.focos.some((f) => f.forca > 0.3) ? 0 : (q.x - (this.porta?.x ?? 0)) * 0.05;
    const comprida = this.focos.some((f) => f.forca > 0.3) ? 0.4 : Math.min(1.15, q.z * 0.16);
    const [tx, ty] = this.ponto(q.x + (this.sol * 1.1 + desvio) * comprida, q.z - comprida);
    const [bx, by] = this.ponto(q.x, q.z);
    p.setTransform(s, 0, (tx - bx) / 100, (ty - by) / 100, x, chao);
    p.globalAlpha = forca;
    p.transform(1, 0, 0, -1, 0, 0);
    p.drawImage(this.silhueta(q), -19, -108, 38, 112);
    p.globalAlpha = 1;
  }

  // Cada pessoa tem duas folhas prontas, a do corpo e a do contorno, refeitas só quando mudam
  folha(q, modo, s) {
    const andando = q.ritmo > 0.02 && modo === "corpo";
    const z = q.caminho?.zf ?? q.z; // quem anda já usa a folha do lugar aonde vai
    s *= q.z / z;
    const longe = limite((z - this.pertoZ) / (this.longeZ - this.pertoZ || 1)) * (this.nevoa ?? 0.5);
    const gris = limite((q.idade - 46 - q.sorte * 14) / 22);
    const velho = Math.round(q.velho * BALDES) / BALDES;
    const cx = [this.luz, q.tipo.o, q.tipo.cabelo, q.tipo.roupa, velho, andando, Math.round(longe * 6), q.marca ? 1 : 0];
    if (modo === "corpo") cx.push(q.roupa, q.pele, Math.round(gris * 6));
    const chave = cx.join();
    q.folhas ??= {};
    const tem = q.folhas[modo];
    const real = s * this.nitidez;
    const escalaBoa = tem && real / tem.s < 1.12 && real / tem.s > 0.6;
    if (tem && tem.chave === chave && (escalaBoa || this.viagem)) return tem;
    if (tem && tem.chave.split(",").slice(1, 4).join() === cx.slice(1, 4).join() && performance.now() > this.verba) { this.faltou = true; return tem; }
    const e = this.viagem ? Math.max(real, tem?.s ?? 0) : real;
    const folha = tem?.folha ?? document.createElement("canvas");
    folha.width = Math.ceil(44 * e) + 4; folha.height = Math.ceil(116 * e) + 4;
    const nova = { folha, chave, s: e, x: 20 * e + 2, y: 108 * e + 2 };
    const c = folha.getContext("2d");
    c.setTransform(e, 0, 0, -e, nova.x, nova.y);
    this.pintar(c, q, modo, { s: e / this.nitidez, longe, gris, velho, andando });
    return (q.folhas[modo] = nova);
  }

  pessoa(c, q) {
    const { s, x, y, giro, passo } = this.postura(q);
    const nz = this.nitidez;
    const por = (f, forca) => {
      const k = (s * nz) / f.s;
      c.globalAlpha = forca * q.some;
      c.setTransform(k * Math.cos(giro), k * Math.sin(-giro), k * Math.sin(giro), k * Math.cos(giro), x * nz, y * nz);
      c.drawImage(f.folha, -f.x, -f.y);
    };
    const k = suave(q.k);
    if (k > 0.01) por(this.folha(q, "linha", s), Math.min(1, k * 1.5));
    if (k < 0.99) {
      const f = this.folha(q, "corpo", s);
      if (q.ritmo > 0.02) this.pernas(c, q, s, x, y, passo, (1 - k) * q.some);
      por(f, 1 - k);
    }
    c.globalAlpha = 1;
  }

  tons(q, L, longe, gris) {
    const escurece = (t) => entre(entre(t, [30, 8, 18], 0.12 + L.escuro), L.nevoa, longe);
    const t = {
      roupa: escurece(ROUPAS[q.roupa]), calca: escurece(CALCAS[q.calca]), pele: escurece(PELES[q.pele]),
      cabelo: escurece(entre(CABELOS[q.cor], BRANCO, gris * 0.86)), camisa: escurece(entre(ROUPAS[(q.roupa + 6) % 8], BRANCO, 0.45)), sapato: escurece([38, 14, 22]),
    };
    if (q.marca) { t.roupa = entre(cor("#008573"), L.nevoa, longe * 0.6); t.calca = entre(cor("#00594e"), L.nevoa, longe * 0.6); t.camisa = entre(cor("#bfe3d6"), L.nevoa, longe * 0.6); }
    return t;
  }

  pernas(c, q, s, x, y, passo, forca) {
    const nz = this.nitidez;
    const fina = q.tipo.roupa !== "calca";
    const longe = limite(((q.caminho?.zf ?? q.z) - this.pertoZ) / (this.longeZ - this.pertoZ || 1)) * (this.nevoa ?? 0.5);
    const t = this.tons(q, LUZES[this.luz], longe, 0);
    c.globalAlpha = forca;
    for (const lado of [1, -1]) {
      const [d, pe] = perna(q.tipo.q, fina, q.ritmo * limite(lado * passo));
      c.setTransform(nz * s * lado, 0, 0, -nz * s, nz * x, nz * y);
      c.fillStyle = rgb(fina ? t.pele : t.calca); c.fill(d);
      c.fillStyle = rgb(t.sapato); c.fill(pe);
    }
  }

  pintar(c, q, modo, { s, longe, gris, velho, andando }) {
    const L = LUZES[this.luz];
    const f = partes(q.tipo, velho);
    const fina = q.tipo.roupa !== "calca";
    const pernas = perna(q.tipo.q, fina, 0);
    const todos = [f.atras, ...f.bracos, ...f.maos, f.tronco, f.pescoco, f.cabeca, f.frente];
    const nosDois = (faca) => { for (const l of [1, -1]) { c.save(); c.scale(l, 1); faca(); c.restore(); } };
    if (modo === "linha") { // traço largo por fora, papel por dentro
      c.lineJoin = c.lineCap = "round";
      c.strokeStyle = rgb(entre(L.traco, L.nevoa, longe * 0.5));
      c.lineWidth = Math.max(2.8 / s, 1.3);
      for (const d of todos) c.stroke(d);
      nosDois(() => { c.stroke(pernas[0]); c.stroke(pernas[1]); });
      c.fillStyle = rgb(entre(L.papel, L.nevoa, longe * 0.35));
      for (const d of todos) c.fill(d);
      nosDois(() => { c.fill(pernas[0]); c.fill(pernas[1]); });
      if (q.bengala && velho > 0.55) { c.lineWidth = Math.max(1.2 / s, 0.6); c.stroke(f.bengala); }
      return;
    }
    const tons = this.tons(q, L, longe, gris);
    const lado = q.x > (this.porta?.x ?? 0) ? 1 : -1;
    if (!andando) nosDois(() => {
      c.fillStyle = rgb(fina ? tons.pele : tons.calca); c.fill(pernas[0]);
      c.fillStyle = rgb(tons.sapato); c.fill(pernas[1]);
    });
    // beira iluminada, do lado da porta
    c.save(); c.translate(-0.75 * lado, 0.5); c.fillStyle = rgb(entre(L.beira, L.nevoa, longe * 0.5));
    for (const d of todos) c.fill(d);
    c.restore();
    c.fillStyle = rgb(tons.cabelo); c.fill(f.atras);
    c.fillStyle = rgb(tons.pele); for (const d of f.maos) c.fill(d);
    c.fillStyle = rgb(tons.roupa); c.fill(f.tronco);
    if (q.tipo.aberta) { c.fillStyle = rgb(tons.camisa); c.fill(f.camisa); }
    c.fillStyle = rgb(entre(tons.roupa, [20, 4, 10], 0.14)); for (const d of f.bracos) c.fill(d);
    c.fillStyle = rgb(entre(tons.pele, [40, 10, 10], 0.16)); c.fill(f.pescoco);
    c.fillStyle = rgb(tons.pele); c.fill(f.cabeca);
    c.fillStyle = rgb(tons.cabelo); c.fill(f.frente);
    if (q.bengala && velho > 0.55) { c.strokeStyle = rgb(tons.sapato); c.lineWidth = 1.1; c.lineCap = "round"; c.stroke(f.bengala); }
    if (s > 1.2) this.detalhes(c, f, tons, s, lado);
  }

  // De perto aparecem gola, dobras e o lado em sombra
  detalhes(c, f, tons, s, lado) {
    const some = limite((s - 1.2) / 1.4);
    const { o, ombro, barra } = f;
    c.lineWidth = 0.32; c.lineCap = "round";
    c.strokeStyle = rgb(entre(tons.roupa, [20, 4, 10], 0.55), 0.8 * some);
    c.beginPath();
    c.moveTo(-3, ombro + 2.6); c.quadraticCurveTo(0, ombro - 2.2, 3, ombro + 2.6);
    for (const l of [1, -1]) {
      c.moveTo(l * (o - 3.2), ombro - 9); c.quadraticCurveTo(l * (o - 2.4), 62, l * (o - 1.3), 50);
      if (barra < 40) { c.moveTo(l * 3.4, 47); c.quadraticCurveTo(l * 4.4, 38, l * 4.8, barra + 1); }
    }
    c.stroke();
    const g = c.createLinearGradient(-o, 0, o + 2, 0);
    g.addColorStop(lado > 0 ? 1 : 0, rgb([24, 4, 12], 0.36 * some)); g.addColorStop(0.55, rgb([24, 4, 12], 0));
    c.fillStyle = g; c.fill(f.tronco); c.fill(f.bracos[lado > 0 ? 0 : 1]);
    c.fillStyle = rgb([24, 4, 12], 0.13 * some); c.beginPath(); c.ellipse(lado * 2.6, f.yc - 0.8, 2.2, 5.2, 0, 0, 7); c.fill();
  }
}

// Cem pessoas em fileiras desencontradas. Quem fica na posição 0 é "ela", na primeira fileira.
export function plateia({ fileiras, largura, z0, passo, sexo = 0 }) {
  let semente = 7;
  const acaso = () => ((semente = (semente * 16807) % 2147483647) / 2147483647);
  const lista = [];
  fileiras.forEach((n, r) => {
    const z = z0 * passo ** r;
    for (let i = 0; i < n; i++) {
      const vao = (largura * z) / z0 / n;
      const x = (i + 0.5 - n / 2) * vao + (r % 2 ? 0.22 : -0.22) * vao + (acaso() - 0.5) * vao * 0.3;
      const zz = z * (1 + (acaso() - 0.5) * 0.045);
      const id = lista.length;
      const genero = sexo === 1 ? "homem" : sexo === 2 ? "mulher" : acaso() < 0.5 ? "homem" : "mulher";
      lista.push({
        id, x, z: zz, casaX: x, casaZ: zz, sorteTipo: acaso(), tipo: TIPOS[genero][(id * 5 + r) % TIPOS[genero].length],
        altura: (genero === "homem" ? 1.02 : 0.955) + (acaso() - 0.5) * 0.1, roupa: Math.floor(acaso() * 8), calca: Math.floor(acaso() * 4),
        pele: Math.floor(acaso() * 5), cor: Math.floor(acaso() * 3), sorte: acaso(), bengala: acaso() < 0.42,
        k: 0, alvoK: 0, idade: 72, alvoIdade: 72, velho: 0, ritmo: 0, fase: 0, some: 1, alvoSome: 1,
      });
    }
  });
  return lista;
}
// Troca o tipo de corpo: 1 homem, 2 mulher
export function trocarSexo(p, sexo) {
  const lista = TIPOS[sexo === 1 ? "homem" : "mulher"];
  p.tipo = lista[p.id * 5 % lista.length];
  p.altura = (sexo === 1 ? 1.02 : 0.955) + (p.sorte - 0.5) * 0.1;
}

// Ordem em que as pessoas mudam: sempre longe de quem já mudou, para ninguém contar um canto vazio.
export function espalhar(pessoas, primeira) {
  const falta = pessoas.filter((p) => p !== primeira);
  const ordem = [falta.splice(41, 1)[0]];
  const perto = new Map(falta.map((p) => [p, Infinity]));
  while (falta.length) {
    const u = ordem.at(-1);
    let melhor = 0;
    falta.forEach((p, i) => {
      perto.set(p, Math.min(perto.get(p), Math.hypot((p.casaX - u.casaX) / p.casaZ, Math.log(p.casaZ / u.casaZ))));
      if (perto.get(p) > perto.get(falta[melhor])) melhor = i;
    });
    ordem.push(falta.splice(melhor, 1)[0]);
  }
  return [...ordem, primeira];
}
