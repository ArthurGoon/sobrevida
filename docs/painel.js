// Página do projeto. Os números vêm de dados.json (scripts/build_page.py) e a conta, de modelo.js.
import { iniciar } from "./historia.js";
import { baixar } from "./baixar.js";

try {
  const [dados] = await Promise.all([baixar("dados.json"), document.fonts?.ready]);
  iniciar(dados);
  document.body.classList.add("pronto");
} catch (erro) {
  document.getElementById("falha").hidden = false;
  console.error(erro);
}
