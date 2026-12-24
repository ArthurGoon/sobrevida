// Peças usadas em toda a página: números em português, SVG e movimento.
export const $ = (id) => document.getElementById(id);
export const parado = matchMedia("(prefers-reduced-motion: reduce)");
export const DIA28 = 27;
export const TETO = 0.8; // acima disso há poucos pacientes reais para conferir a previsão

export const numero = (v, casas = 0) =>
  v.toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
export const sinal = (v, casas = 0) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${numero(Math.abs(v), casas)}`;

export function svg(pai, tag, atributos = {}, texto) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(atributos)) if (v !== undefined) e.setAttribute(k, v);
  if (texto !== undefined) e.textContent = texto;
  pai.append(e);
  return e;
}

export function novo(tag, propriedades = {}, ...filhos) {
  const e = Object.assign(document.createElement(tag), propriedades);
  e.append(...filhos);
  return e;
}

// Leva um valor de um ponto a outro. Devolve a função que interrompe.
export function levar(de, ate, ms, passo, fim = () => {}) {
  if (parado.matches || ms <= 0) { passo(ate); fim(); return () => {}; }
  let quadro;
  let inicio;
  const andar = (agora) => {
    inicio ??= agora;
    const t = Math.min(1, (agora - inicio) / ms);
    passo(de + (ate - de) * (1 - (1 - t) ** 3));
    if (t < 1) quadro = requestAnimationFrame(andar); else fim();
  };
  quadro = requestAnimationFrame(andar);
  return () => cancelAnimationFrame(quadro);
}

// Chama uma vez quando o elemento entra na tela.
export function aoEntrar(elemento, faca, parte = 0.35) {
  const olho = new IntersectionObserver((vistos) => {
    if (vistos.some((v) => v.isIntersecting)) { olho.disconnect(); faca(); }
  }, { threshold: parte });
  olho.observe(elemento);
}

// O desenho usa a largura real, para a letra não encolher no celular.
export function tela(elemento, altura) {
  const largura = Math.max(260, Math.round(elemento.getBoundingClientRect().width));
  elemento.replaceChildren();
  elemento.setAttribute("viewBox", `0 0 ${largura} ${altura}`);
  elemento.setAttribute("height", altura);
  return largura;
}

export function aoMudarLargura(faca) {
  let largura = innerWidth;
  addEventListener("resize", () => {
    if (innerWidth === largura) return;
    largura = innerWidth;
    faca();
  });
}
