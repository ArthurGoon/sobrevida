// Página do projeto. Os números vêm de dados.json (scripts/build_page.py) e a conta, de modelo.js.
import { $, novo, numero, sinal } from "./comum.js";
import { iniciarDuelo } from "./duelo.js";
import { iniciarPaciente } from "./paciente.js";
import { iniciarTempo } from "./tempo.js";

const MODELOS = {
  deephit: "DeepHit, rede neural", deepsurv: "DeepSurv, rede neural", loghaz: "Logistic hazard, rede neural",
  finegray: "Fine-Gray, clássico", coxcs: "Cox, clássico", rsf: "Random Survival Forest, clássico",
};

function tabela(d) {
  const linhas = [...d.comparacao].sort((a, b) => b.c - a.c).map((m) => {
    const dif = m.c_dif?.map((v) => sinal(v * 100, 1));
    const celulas = [numero(m.c * 100, 1), dif ? `${dif[0]} (${dif[1]} a ${dif[2]})` : "referência", numero(m.erro * 100, 1)];
    return novo("tr", {}, novo("th", { scope: "row", textContent: MODELOS[m.modelo] }), ...celulas.map((t) => novo("td", { textContent: t })));
  });
  $("tabela").replaceChildren(...linhas);
}

try {
  const resposta = await fetch("dados.json");
  if (!resposta.ok) throw new Error(resposta.status);
  const d = await resposta.json();
  document.body.classList.add("pronto");
  iniciarPaciente(d);
  iniciarDuelo(d);
  iniciarTempo(d);
  tabela(d);
} catch (erro) {
  document.body.classList.remove("pronto");
  $("falha").hidden = false;
  console.error(erro);
}
