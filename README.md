# Sobrevida

[![CI](https://github.com/ArthurGoon/sobrevida/actions/workflows/ci.yml/badge.svg)](https://github.com/ArthurGoon/sobrevida/actions/workflows/ci.yml)

**Redes neurais preveem melhor que a estatística clássica quem corre risco de morrer em uma internação respiratória grave?**

[![A página do projeto: 100 pessoas entram em um hospital, e as mortes previstas mudam quando a idade é arrastada](docs/painel.gif)](https://arthurgoon.github.io/sobrevida/)

### **[Abrir a página](https://arthurgoon.github.io/sobrevida/)**

Arraste a idade e veja 100 pessoas responderem. Depois, dispute com os dois modelos e atualize os dados de um deles. As contas rodam no navegador. Não é ferramenta médica.

## Resultado

- **Rede neural e estatística clássica empatam.** Em 100 duplas de pacientes, a DeepHit, a melhor rede, acerta quem morreu primeiro em 66,1. O Fine-Gray, o melhor modelo clássico, acerta 66,0. No sorteio seriam 50.
- **O modelo envelhece.** A mortalidade na internação caiu de cerca de 32% para 25%. Em até 28 dias, o Fine-Gray treinado com 2020 e 2021 previu 28 mortes em cada 100 internados de 2023 e 2024. Foram 22.
- **Atualizar os dados vale mais que trocar de modelo.** Treinado com internações recentes, o mesmo Fine-Gray acerta 68,6 duplas em 100, e a previsão volta para perto do que aconteceu.

![Cena da página: 28 mortes previstas em cada 100 internados e 22 que aconteceram](docs/tempo.png)

**Na prática:** o Fine-Gray com treino atualizado é a melhor escolha. Treina em cerca de 2 minutos, contra 16 da DeepHit, e é mais fácil de explicar. A rede só leva vantagem clara para separar quem morre na primeira semana: 67,3 duplas em 100, contra 65,9.

![Diferença de cada modelo para o Fine-Gray em ordenar pacientes e em acertar a probabilidade](results/figures/main_figure.png)

*Teste em 194.612 internações de 2023 e 2024. Quando o traço cruza o zero, não há diferença clara. A margem de erro de 95% leva em conta a amostra de treino e o fato de pacientes da mesma cidade se parecerem.*

## Como foi feito

1. **Dados.** Internações de adultos por síndrome respiratória aguda grave no [SIVEP-Gripe](https://dadosabertos.saude.gov.br/dataset/srag-2019-a-2026), base pública e anônima do Ministério da Saúde. São 2,4 milhões nos quatro anos usados.
2. **O que se prevê.** A chance de o paciente morrer no hospital até cada dia, por até 60 dias. A alta encerra esse risco. Tratar a alta como um paciente que só "sumiu" da conta inflaria o risco de óbito, por isso o estudo usa modelos de riscos competitivos.
3. **Treino no passado, teste no futuro.** Os modelos aprendem com 100 mil internações de 2020 e 2021 e são testados em todas as de 2023 e 2024 com desfecho conhecido, como aconteceria em uso real.
4. **Só o que se sabe na internação.** Idade, sintomas, doenças, região e vacinas tomadas antes de adoecer. UTI, ventilação, exames e diagnóstico final ficam de fora, porque vêm depois.
5. **Modelos.** Três clássicos (Cox, Fine-Gray e Random Survival Forest) e três redes neurais (DeepSurv, DeepHit e logistic hazard). Todos, menos o Random Survival Forest, foram treinados com dez amostras diferentes, porque o resultado muda com os pacientes sorteados para o treino.
6. **Medidas.** O índice C mede se o modelo ordena bem os pacientes: em média 0,661 na DeepHit e 0,660 no Fine-Gray. Antes de arredondar, a diferença é de 0,002, com margem de 95% entre -0,002 e 0,005 (`check_samples.csv` e `samples_vs_finegray.csv`). O erro médio do risco compara o previsto com a parcela que morreu, em dez grupos de pacientes: 1,9 ponto percentual no período do treino, 6,0 em 2023 e 2024 e 1,0 com o treino atualizado. Em outras dez amostras de treino antigo, o erro ficou entre 3,3 e 5,4.

O protocolo está em [docs/design.md](docs/design.md) e todos os resultados, em [docs/results.md](docs/results.md) (em inglês).

## Como ler os números

- **São associações, não causas.** Tosse e asma aparecem com risco menor, o que não quer dizer que protejam: todos na base já estavam graves o bastante para internar.
- **Vale para quem tem desfecho conhecido.** De 11% a 12% das internações de cada ano não têm, e mortes depois da alta não aparecem na base.
- **O ganho dos dados recentes** foi medido nos mesmos anos do novo treino, em municípios que o modelo não viu. Ele mostra quanto custa um treino antigo.
- **Risco previsto acima de 80% é exagerado:** nesse grupo, 59% morreram em até 28 dias.
- **Três ou quatro doses contra covid são extrapolação:** quase ninguém as tinha em 2020 e 2021.

## Como rodar

Python 3.12, sem placa de vídeo. Os tempos são de um computador com 4 núcleos e 6 GB de memória.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
make all          # baixa 300 MB de dados públicos, treina e avalia os seis modelos (1 h 15 min)
make robustness   # dez sementes por rede e margem de erro por município (40 min)
make checks       # treino recente, dez amostras de treino e ajuste do Fine-Gray (perto de 1 h)
make page report  # dados da página, figura principal e conferência dos números do texto
make test lint
```

`make robustness` e `make checks` aproveitam os treinos já listados em `results/tables`. Para refazer tudo, apague `seed_runs.csv` e `sensitivity_runs.csv` (mais duas horas) e `check_samples.csv`. `make app-assets app` abre uma versão local com os seis modelos.

```text
docs/            página, protocolo e resultados detalhados
src/sobrevida/   dados, modelos, métricas e análises
results/         tabelas e figuras geradas pelo código, só com totais
tests/           regras dos dados, métricas, modelos, página e números do texto
app/             versão local com os seis modelos
data/            origem dos dados e conferência dos arquivos
```

**Ferramentas:** Python (PyTorch, pycox, lifelines, scikit-survival, DuckDB, SHAP) e JavaScript puro na página. Código com [licença MIT](LICENSE), dados com licença CC-BY.

<details>
<summary>English summary</summary>

**Do survival neural networks beat classical models at predicting in-hospital death?** Six models were trained on 100,000 admissions for severe acute respiratory illness in Brazil (2020 and 2021) and tested on all 194,612 of 2023 and 2024, with discharge as a competing event.

- **No network clearly ranks patients better than Fine-Gray**, the best classical model. Over ten training samples, the best one (DeepHit) has a C-index of 0.661 against 0.660, a difference of 0.002 before rounding, with a 95% interval from -0.002 to 0.005 (`check_samples.csv`, `samples_vs_finegray.csv`). DeepSurv is also level and the logistic hazard network is worse.
- **DeepHit is better at one thing:** telling who dies in the first 7 days, with an AUC of 0.673 against 0.659.
- **Recent data matter more than the model.** Fine-Gray trained on 2023 and 2024, and scored on municipalities it did not see, reaches 0.686 (`check_period.csv`).

Intervals resample whole municipalities. Associations are not causal effects, and this is not a clinical tool. Protocol: [docs/design.md](docs/design.md). All results: [docs/results.md](docs/results.md). [Interactive demo](https://arthurgoon.github.io/sobrevida/) (in Portuguese).

</details>
