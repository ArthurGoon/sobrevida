// Compara a conta do navegador (docs/modelo.js) com a do código em Python, gravada em dados.json.
// Uso: node tests/page.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { deepHit, entrada, fineGray } from "../docs/modelo.js";

const d = JSON.parse(readFileSync(new URL("../docs/dados.json", import.meta.url)));
let pior = 0;
for (const caso of d.exemplos) {
  const x = entrada(caso.respostas, d.entrada);
  assert.equal(x.length, 76);
  for (const [nome, curva] of [["finegray", fineGray(x, d.finegray)], ["deephit", deepHit(x, d.deephit, d.dias)]]) {
    curva.forEach((v, i) => {
      assert.ok(v >= 0 && v <= 1 && (i === 0 || v >= curva[i - 1]), `${nome} fora de ordem no dia ${d.dias[i]}`);
      pior = Math.max(pior, Math.abs(v - caso[nome][i]));
    });
  }
}
assert.ok(pior < 1e-4, `diferença de ${pior} entre a página e o modelo`);

// Risco sobe com a idade no Fine-Gray, para o mesmo paciente, em toda a faixa do formulário.
const base = d.exemplos[0].respostas;
let antes = 0;
for (let age = 18; age <= 100; age++) {
  const risco = fineGray(entrada({ ...base, age }, d.entrada), d.finegray)[27];
  assert.ok(risco > antes, `risco caiu aos ${age} anos`);
  antes = risco;
}
console.log(`ok: ${d.exemplos.length} pacientes, maior diferença ${pior.toExponential(1)}`);
