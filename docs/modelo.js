// Os dois modelos da página, sem nada de tela. Lê os parâmetros de dados.json, gerado por
// scripts/build_page.py, e repete a conta do código em Python (src/sobrevida).
// tests/page.test.mjs confere as duas contas nos mesmos pacientes inventados.

// Respostas do paciente (códigos do SIVEP: 1 sim, 2 não, 9 não sabe) viram a linha de entrada.
export function entrada(p, { variaveis, nos, idade, curva_media, curva_desvio, dias, doses }) {
  const cubo = (v) => Math.max(v, 0) ** 3;
  const [primeiro, penultimo, ultimo] = [nos[0], nos.at(-2), nos.at(-1)];
  const valor = {
    age_z: (p.age - idade[0]) / idade[1],
    days_sym_z: (p.days_sym - dias[0]) / dias[1],
    n_doses_z: (p.n_doses - doses[0]) / doses[1],
    sex_M: p.sex === 1 ? 1 : 0,
    gestant_yes: p.gestant >= 1 && p.gestant <= 4 ? 1 : 0,
    VACINA_COV_yes: p.covid_vax === 1 ? 1 : 0,
    [`region_${p.region}`]: 1,
    [`race_${p.race}`]: 1,
    [`zone_${p.zone}`]: 1,
  };
  for (let j = 0; j < nos.length - 2; j++) {
    const termo = cubo(p.age - nos[j])
      - (cubo(p.age - penultimo) * (ultimo - nos[j])) / (ultimo - penultimo)
      + (cubo(p.age - ultimo) * (penultimo - nos[j])) / (ultimo - penultimo);
    valor[`age_rcs${j + 1}`] = (termo / (ultimo - primeiro) ** 2 - curva_media[j]) / curva_desvio[j];
  }
  return variaveis.map((nome) => {
    if (nome in valor) return valor[nome];
    const [, campo, tipo] = nome.match(/^(.+)_(yes|unk)$/) ?? [];
    if (campo in p && campo === campo.toUpperCase()) {
      return tipo === "yes" ? Number(p[campo] === 1) : Number(p[campo] !== 1 && p[campo] !== 2);
    }
    return 0;
  });
}

// Fine-Gray: risco(t) = 1 - exp(-base(t) * exp(soma dos coeficientes))
export function fineGray(x, { posicao, coef, media, base }) {
  const soma = posicao.reduce((s, i, k) => s + (x[i] - media[k]) * coef[k], 0);
  return base.map((h) => 1 - Math.exp(-h * Math.exp(soma)));
}

// DeepHit: duas camadas e uma saída por causa (óbito, alta) e por intervalo de tempo
export function deepHit(x, { camadas, cortes }, dias) {
  let v = x;
  camadas.forEach(({ w, b, escala, desloca }) => {
    const z = w.map((linha, i) => linha.reduce((s, peso, k) => s + peso * v[k], b[i]));
    v = escala ? z.map((a, i) => Math.max(a, 0) * escala[i] + desloca[i]) : z;
  });
  const maior = Math.max(0, ...v);
  const exp = v.map((a) => Math.exp(a - maior));
  const total = exp.reduce((s, a) => s + a, Math.exp(-maior)); // a parcela extra é "sem evento"
  let soma = 0;
  const acumulado = cortes.map((_, k) => (soma += exp[k] / total)); // as primeiras saídas são o óbito
  const xs = [0, ...cortes];
  const ys = [0, ...acumulado];
  return dias.map((dia) => {
    const t = Math.floor(dia - 0.5) + 0.5;
    let i = xs.findLastIndex((c) => c <= t);
    i = Math.min(Math.max(i, 0), xs.length - 2);
    const peso = Math.min(Math.max((t - xs[i]) / (xs[i + 1] - xs[i]), 0), 1);
    return ys[i] * (1 - peso) + ys[i + 1] * peso;
  });
}
