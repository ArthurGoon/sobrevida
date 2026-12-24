// Página do projeto. Os números vêm de dados.json (scripts/build_page.py) e a conta, de modelo.js.
import { iniciar } from "./historia.js";

try {
  const [resposta] = await Promise.all([fetch("dados.json"), document.fonts?.ready]);
  if (!resposta.ok) throw new Error(resposta.status);
  iniciar(await resposta.json());
  document.body.classList.add("pronto");
} catch (erro) {
  document.getElementById("falha").hidden = false;
  console.error(erro);
}
