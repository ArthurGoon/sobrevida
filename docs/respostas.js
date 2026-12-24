// As respostas do paciente: nomes, formulário e a ligação com os dois modelos.
import { $, DIA28, novo } from "./comum.js";
import { deepHit, entrada, fineGray } from "./modelo.js";

const SINTOMAS = {
  DISPNEIA: "Falta de ar", SATURACAO: "Oxigênio baixo", FEBRE: "Febre", TOSSE: "Tosse", DESC_RESP: "Desconforto respiratório",
  GARGANTA: "Dor de garganta", FADIGA: "Cansaço", DIARREIA: "Diarreia", VOMITO: "Vômito", DOR_ABD: "Dor abdominal",
  PERD_OLFT: "Perda de olfato", PERD_PALA: "Perda de paladar",
};
const DOENCAS = {
  CARDIOPATI: "Doença do coração", DIABETES: "Diabetes", RENAL: "Doença renal", OBESIDADE: "Obesidade", PNEUMOPATI: "Doença do pulmão",
  ASMA: "Asma", NEUROLOGIC: "Doença neurológica", IMUNODEPRE: "Imunidade baixa", HEPATICA: "Doença do fígado",
  HEMATOLOGI: "Doença do sangue", SIND_DOWN: "Síndrome de Down",
};
const NOMES = { ...SINTOMAS, ...DOENCAS };
export const CAMPOS = Object.keys(NOMES);
export const nomeNaFrase = (campo) => (campo === "SIND_DOWN" ? NOMES[campo].replace("S", "s") : NOMES[campo].toLowerCase());
export const lista = (nomes) => (nomes.length < 2 ? nomes.join("") : `${nomes.slice(0, -1).join(", ")} e ${nomes.at(-1)}`);

export function criarContas(d) {
  return {
    curva: (r) => fineGray(entrada(r, d.entrada), d.finegray),
    classico: (r) => fineGray(entrada(r, d.entrada), d.finegray)[DIA28] * 100,
    rede: (r) => deepHit(entrada(r, d.entrada), d.deephit, d.dias)[DIA28] * 100,
  };
}

const escolha = (nome) => Number(document.querySelector(`input[name=${nome}]:checked`).value);

export function montarFormulario(base, aoMudar) {
  for (const [id, itens] of [["sintomas", SINTOMAS], ["doencas", DOENCAS]]) {
    for (const [campo, nome] of Object.entries(itens)) {
      $(id).append(novo("label", {}, novo("input", { type: "checkbox", id: campo }), novo("span", { textContent: nome })));
    }
  }
  const preencher = (r) => {
    for (const c of ["age", "region", "days_sym"]) $(c).value = r[c];
    for (const c of ["sex", "n_doses", "VACINA"]) document.querySelector(`input[name=${c}][value="${r[c]}"]`).checked = true;
    for (const c of CAMPOS) $(c).checked = r[c] === 1;
  };
  const ler = () => {
    const r = { ...base, age: Number($("age").value), region: $("region").value, days_sym: Number($("days_sym").value) };
    for (const c of ["sex", "n_doses", "VACINA"]) r[c] = escolha(c);
    r.covid_vax = r.n_doses ? 1 : 2;
    for (const c of CAMPOS) r[c] = $(c).checked ? 1 : 2;
    return r;
  };
  preencher(base);
  $("form").addEventListener("input", aoMudar);
  $("form").addEventListener("submit", (e) => e.preventDefault());
  return { ler, preencher };
}
