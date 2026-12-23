# Sobrevida

[![CI](https://github.com/ArthurGoon/sobrevida/actions/workflows/ci.yml/badge.svg)](https://github.com/ArthurGoon/sobrevida/actions/workflows/ci.yml)

**Redes neurais preveem melhor que a estatística clássica quem corre risco de morrer em uma internação respiratória grave?**

Um bom modelo de risco ajuda um hospital a saber a quem dar atenção primeiro. Trocar um modelo simples por uma rede neural custa mais para treinar, explicar e manter. Este estudo mede o que se ganha com a troca, em internações reais de todo o Brasil.

**[Abrir a demonstração](https://arthurgoon.github.io/sobrevida/)**: monte um paciente fictício e veja a curva de risco do modelo clássico e da rede neural, ao lado do que aconteceu com internados de risco parecido. É um estudo, não uma ferramenta médica.

[![Página com um paciente fictício, o risco previsto pelos dois modelos e a curva dos internados parecidos](docs/painel.png)](https://arthurgoon.github.io/sobrevida/)

## Resultado

- **A melhor rede ganha por pouco.** Em 100 pares de pacientes, a DeepHit acerta quem corre mais risco em 66,6. O Fine-Gray, o melhor modelo clássico, acerta 65,9. No sorteio seriam 50.
- **Nenhuma rede acerta claramente mais a probabilidade de óbito.** A DeepHit até erra um pouco mais nos riscos de 7 e 14 dias.
- **Dados recentes ajudam mais que trocar de modelo.** O mesmo Fine-Gray, treinado com internações de 2023 e 2024 em vez de 2020 e 2021, acerta 68,6 pares em 100.
- **O risco previsto envelhece.** O erro médio do risco em 28 dias era de 1,9 ponto percentual no período do treino e passou a 6,0 pontos em 2023 e 2024, porque a mortalidade caiu e os modelos continuaram esperando a de antes.

![Diferença de cada modelo para o Fine-Gray em ordenar pacientes e em acertar a probabilidade](results/figures/main_figure.png)

*Teste em 194.612 internações de 2023 e 2024. A margem de erro leva em conta que pacientes da mesma cidade se parecem.*

**Na prática:** o Fine-Gray é a escolha mais sensata aqui. Treina em segundos, dá sempre o mesmo resultado e perde menos de 1 par em 100 para a melhor rede. O esforço rende mais em manter o treino atualizado.

## Como foi feito

1. **Dados.** Internações de adultos por síndrome respiratória aguda grave no [SIVEP-Gripe](https://dadosabertos.saude.gov.br/dataset/srag-2019-a-2026), base pública e anônima do Ministério da Saúde. São 2,4 milhões nos quatro anos usados.
2. **O que se prevê.** A chance de o paciente morrer no hospital até cada dia, por até 60 dias. A alta encerra esse risco. Tratar a alta como um paciente que só "sumiu" da conta inflaria o risco de óbito, por isso o estudo usa modelos de riscos competitivos.
3. **Treino no passado, teste no futuro.** Os modelos aprendem com 100 mil internações de 2020 e 2021 e são testados em todas as de 2023 e 2024, como aconteceria em uso real.
4. **Só o que se sabe na internação.** Idade, sintomas, doenças, região e vacinas tomadas antes de adoecer. UTI, ventilação, exames e diagnóstico final ficam de fora, porque vêm depois.
5. **Modelos.** Três clássicos (Cox, Fine-Gray e Random Survival Forest) e três redes neurais (DeepSurv, DeepHit e logistic hazard). Cada rede foi treinada dez vezes, porque o resultado muda de um treino para outro.
6. **Medidas.** O índice C mede se o modelo ordena bem os pacientes: 0,666 na DeepHit e 0,659 no Fine-Gray, uma diferença de 0,007, com margem de 95% entre 0,004 e 0,010 (`model_comparison.csv` e `network_vs_finegray.csv`). O erro médio do risco compara o previsto com a parcela que morreu, em dez grupos de pacientes.

O protocolo está em [docs/design.md](docs/design.md) e todos os resultados, em [docs/results.md](docs/results.md) (em inglês).

## Limites

- São associações, não causas. Quem tem tosse ou asma aparece com risco menor porque todos na base já estavam internados, não porque isso proteja.
- Cerca de 11% a 12% das internações de adultos em cada ano não têm desfecho conhecido e ficaram de fora. Mortes depois da alta não aparecem.
- Vacinas e infecção hospitalar são campos que podem ser completados depois da internação. A regra de datas descarta vacina recente, e a DeepHit continua à frente quando cada um dos dois sai da conta.
- A base não identifica o paciente, então uma nova internação conta como outra pessoa.
- Todos os modelos usam a mesma amostra de 100 mil internações, para caber em um notebook. Com mais dados, as redes poderiam ganhar mais. Isso não foi testado.
- Nos riscos mais altos o modelo exagera: de quem tinha mais de 80% previsto, 59% morreram em até 28 dias.
- O teste com dados recentes usa municípios que o modelo não viu, mas nos mesmos anos. Ele mostra quanto se perde com um treino antigo, não o desempenho no ano seguinte.

## Como rodar

Python 3.12, sem placa de vídeo. O projeto foi feito em um notebook com 4 núcleos e 6 GB de memória.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
make all          # baixa 300 MB de dados públicos, treina e avalia os seis modelos (1 h 15 min)
make robustness   # dez treinos por rede e margem de erro por município (40 min)
make checks       # treino recente, outras amostras de treino e ajuste do Fine-Gray
make page report  # dados da demonstração, figura principal e conferência dos números do texto
make test lint
```

`make robustness` aproveita os treinos já listados em `results/tables`. Para refazer os 50, apague `seed_runs.csv` e `sensitivity_runs.csv` (mais duas horas). `make app-assets app` abre uma versão local com os seis modelos.

```text
docs/            demonstração, protocolo e resultados detalhados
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

- **DeepHit** ranks patients slightly better than Fine-Gray, the best classical model: C-index 0.666 against 0.659, a difference of 0.007 with a 95% interval from 0.004 to 0.010 over ten training seeds (`model_comparison.csv`, `network_vs_finegray.csv`). Its probabilities are not better.
- **DeepSurv** cannot be told apart from Fine-Gray, and the **logistic hazard** network ranks patients worse.
- **Recent data matter more than the model.** Fine-Gray trained on 2023 and 2024, and scored on municipalities it did not see, reaches 0.686 (`check_period.csv`).

Intervals resample whole municipalities. Associations are not causal effects, and this is not a clinical tool. Protocol: [docs/design.md](docs/design.md). All results: [docs/results.md](docs/results.md). [Interactive demo](https://arthurgoon.github.io/sobrevida/) (in Portuguese).

</details>
