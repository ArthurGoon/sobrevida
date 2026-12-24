# Sobrevida

[![CI](https://github.com/ArthurGoon/sobrevida/actions/workflows/ci.yml/badge.svg)](https://github.com/ArthurGoon/sobrevida/actions/workflows/ci.yml)

**Redes neurais preveem melhor que a estatística clássica quem corre risco de morrer em uma internação respiratória grave?**

[![Página do projeto: 100 pessoas desenhadas por um traço só, e a contagem de mortes previstas mudando com o paciente](docs/painel.gif)](https://arthurgoon.github.io/sobrevida/)

### **[Abrir o painel](https://arthurgoon.github.io/sobrevida/)**

Mude o paciente e veja 100 pessoas responderem. Depois compare a sua escolha com a dos dois modelos e veja a previsão envelhecer. É um estudo, não uma ferramenta médica.

Um bom modelo de risco ajuda um hospital a saber a quem dar atenção primeiro. Trocar um modelo simples por uma rede neural custa mais para treinar, explicar e manter. Este estudo mede o que se ganha com a troca, em internações reais de todo o Brasil.

## Resultado

- **Nenhuma rede ganha com clareza.** Em 100 pares de pacientes, a DeepHit, a melhor rede, acerta quem corre mais risco em 66,1. O Fine-Gray, o melhor modelo clássico, acerta 66,0. No sorteio seriam 50.
- **A vantagem da rede está nos primeiros dias.** Para separar quem morre na primeira semana, a DeepHit acerta 67,3 pares em 100, contra 65,9 do Fine-Gray. Ela foi melhor nos dez treinos comparados.
- **Dados recentes ajudam mais que trocar de modelo.** O mesmo Fine-Gray, treinado com internações de 2023 e 2024 em vez de 2020 e 2021, acerta 68,6 pares em 100.
- **O risco previsto envelhece.** A mortalidade caiu de cerca de 32% para 25%, e o modelo continuou prevendo a de antes. O erro médio do Fine-Gray no risco em 28 dias era de 1,9 ponto percentual no período do treino e passou a 6,0 pontos em 2023 e 2024. Em outras dez amostras de treino, ficou entre 3,3 e 5,4.

![Diferença de cada modelo para o Fine-Gray em ordenar pacientes e em acertar a probabilidade](results/figures/main_figure.png)

*Teste em 194.612 internações de 2023 e 2024. Quando o traço cruza o zero, não dá para dizer que há diferença. A margem de erro leva em conta a amostra de treino e o fato de pacientes da mesma cidade se parecerem.*

![Mortes previstas e mortes que aconteceram em dez grupos de internados](docs/tempo.png)

*O mesmo modelo em 2023 e 2024: em cada grupo, a previsão fica acima do que aconteceu.*

**Na prática:** o Fine-Gray é a escolha mais sensata aqui. Treina em cerca de 2 minutos, contra 16 da DeepHit, é mais fácil de explicar e empata com a melhor rede no geral. A DeepHit só faria sentido para ordenar o risco da primeira semana. O esforço rende mais em manter o treino atualizado.

## Como foi feito

1. **Dados.** Internações de adultos por síndrome respiratória aguda grave no [SIVEP-Gripe](https://dadosabertos.saude.gov.br/dataset/srag-2019-a-2026), base pública e anônima do Ministério da Saúde. São 2,4 milhões nos quatro anos usados.
2. **O que se prevê.** A chance de o paciente morrer no hospital até cada dia, por até 60 dias. A alta encerra esse risco. Tratar a alta como um paciente que só "sumiu" da conta inflaria o risco de óbito, por isso o estudo usa modelos de riscos competitivos.
3. **Treino no passado, teste no futuro.** Os modelos aprendem com 100 mil internações de 2020 e 2021 e são testados em todas as de 2023 e 2024 com desfecho conhecido, como aconteceria em uso real.
4. **Só o que se sabe na internação.** Idade, sintomas, doenças, região e vacinas tomadas antes de adoecer. UTI, ventilação, exames e diagnóstico final ficam de fora, porque vêm depois.
5. **Modelos.** Três clássicos (Cox, Fine-Gray e Random Survival Forest) e três redes neurais (DeepSurv, DeepHit e logistic hazard). Todos, menos o Random Survival Forest, foram treinados com dez amostras diferentes, porque o resultado muda com os pacientes sorteados para o treino.
6. **Medidas.** O índice C mede se o modelo ordena bem os pacientes: em média 0,661 na DeepHit e 0,660 no Fine-Gray. A diferença é de 0,002, com margem de 95% entre -0,002 e 0,005 (`check_samples.csv` e `samples_vs_finegray.csv`). O erro médio do risco compara o previsto com a parcela que morreu, em dez grupos de pacientes.

O protocolo está em [docs/design.md](docs/design.md) e todos os resultados, em [docs/results.md](docs/results.md) (em inglês).

## Limites

- São associações, não causas. Quem tem tosse ou asma aparece com risco menor, e isso não quer dizer que protejam: todos na base já estavam internados, o que distorce a comparação.
- Cerca de 11% a 12% das internações de adultos em cada ano não têm desfecho conhecido e ficaram de fora. Mortes depois da alta não aparecem.
- Vacinas e infecção hospitalar são campos que podem ser completados depois da internação. A regra de datas descarta vacina recente. Sem os campos de vacina, o erro do risco fica perto do dobro no Fine-Gray e na DeepHit.
- A base não identifica o paciente, então uma nova internação conta como outra pessoa.
- Cada treino usa 100 mil internações, para caber em um notebook. Com mais dados, as redes poderiam ganhar mais. Isso não foi testado.
- Nos riscos mais altos o modelo exagera: de quem tinha mais de 80% previsto, 59% morreram em até 28 dias.
- O teste com dados recentes usa municípios que o modelo não viu, mas nos mesmos anos. Ele mostra quanto se perde com um treino antigo, não o desempenho no ano seguinte.

## Como rodar

Python 3.12, sem placa de vídeo. O projeto foi feito em um notebook com 4 núcleos e 6 GB de memória.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
make all          # baixa 300 MB de dados públicos, treina e avalia os seis modelos (1 h 15 min)
make robustness   # dez sementes por rede e margem de erro por município (40 min)
make checks       # treino recente, dez amostras de treino e ajuste do Fine-Gray (perto de 1 h)
make page report  # dados da demonstração, figura principal e conferência dos números do texto
make test lint
```

`make robustness` e `make checks` aproveitam os treinos já listados em `results/tables`. Para refazer tudo, apague `seed_runs.csv` e `sensitivity_runs.csv` (mais duas horas) e `check_samples.csv`. `make app-assets app` abre uma versão local com os seis modelos.

```text
docs/            painel, protocolo e resultados detalhados
src/sobrevida/   dados, modelos, métricas e análises
results/         tabelas e figuras geradas pelo código, só com totais
tests/           regras dos dados, métricas, modelos, demonstração e números do texto
app/             versão local com os seis modelos
data/            origem dos dados e conferência dos arquivos
```

**Ferramentas:** Python (PyTorch, pycox, lifelines, scikit-survival, DuckDB, SHAP) e JavaScript na demonstração. Código com [licença MIT](LICENSE), dados com licença CC-BY.

<details>
<summary>English summary</summary>

**Do survival neural networks beat classical models at predicting in-hospital death?** Six models were trained on 100,000 admissions for severe acute respiratory illness in Brazil (2020 and 2021) and tested on all 194,612 of 2023 and 2024, with discharge as a competing event.

- **No network clearly ranks patients better than Fine-Gray**, the best classical model. Over ten training samples, the best one (DeepHit) has a C-index of 0.661 against 0.660, a difference of 0.002 with a 95% interval from -0.002 to 0.005 (`check_samples.csv`, `samples_vs_finegray.csv`). DeepSurv is also level and the logistic hazard network is worse.
- **DeepHit is better at one thing:** telling who dies in the first 7 days, with an AUC of 0.673 against 0.659.
- **Recent data matter more than the model.** Fine-Gray trained on 2023 and 2024, and scored on municipalities it did not see, reaches 0.686 (`check_period.csv`).

Intervals resample whole municipalities. Associations are not causal effects, and this is not a clinical tool. Protocol: [docs/design.md](docs/design.md). All results: [docs/results.md](docs/results.md). [Interactive demo](https://arthurgoon.github.io/sobrevida/) (in Portuguese).

</details>
