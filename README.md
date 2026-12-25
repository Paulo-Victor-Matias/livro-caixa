# 🚗 Livro-caixa do motorista

**Controle de turnos, custos e lucro para quem roda de Uber e 99, em regime de competência.**

Quanto sobra de verdade rodando de Uber e 99, quando entram na conta o seguro, o IPVA, os pneus, a depreciação do carro e a parte que o app fica de cada corrida? Este projeto responde com dados, com cada custo aberto item por item:

- Qual o **R$/km mínimo** para aceitar uma corrida?
- **UberX ou Prioridade**: qual paga mais por hora?
- Qual **horário** e **dia da semana** dão mais lucro por hora?
- Qual o **resultado do mês** no caixa e na competência?

> Projeto de portfólio em engenharia de dados, construído a partir de um problema real: a minha rotina como motorista de aplicativo em Uberlândia/MG, somada à formação em Gestão Financeira.

| Hoje (celular) | Painel (celular) | Lançar rápido (conversa) |
|---|---|---|
| ![Hoje](docs/hoje.png) | ![Painel](docs/painel_celular.png) | ![Lançar rápido](docs/chat.png) |

*Imagens geradas com os dados fictícios do projeto.*

## Feito para usar no celular, entre uma corrida e outra

- **Cinco abas fixas no topo**, um toque só: 🏠 Hoje · 🕒 Turno · ⛽ Gastos · 📊 Painel · ☰ Mais. A aba atual fica no endereço (`?aba=painel`), então recarregar a página mantém onde você estava.
- **Hoje** é o painel de bordo: turno aberto (desde quando, odômetro), ganho de hoje, da semana e do mês, a faixa de **R$/km para recusar, aceitar ou comemorar** a corrida e o lançamento por conversa.
- **Turno** abre já na ação que faz sentido (encerrar, se há turno aberto) e sugere o último odômetro e o último app usados.
- **Formulários que só enviam no botão**: preencher um campo não recarrega a tela, e o Enter do teclado do celular não salva pela metade. Mudar a categoria redesenha só o formulário, não o app inteiro (`st.form` + `st.fragment`).
- **Gastos**: abastecimento, despesas do carro e ganhos extras (gorjeta, bônus). As categorias mais usadas aparecem primeiro, e dá para **criar categorias com o nome que quiser** (ex.: "Uber Shop"), que o Lançar rápido passa a reconhecer.
- **Painel**: desempenho, Uber x 99, custos, metas e o **resumo da semana e do mês**. **Mais**: corrigir ou excluir registros, importar relatórios e ajustes do carro.

O banco ainda tem centro de custo (migration `003_foco_motorista.sql` deixou só o *Carro*), o que mantém aberta a porta para um módulo de finanças da família no futuro sem misturar com o app de trabalho.

## O problema que este projeto resolve

Planilhas e apps de controle para motorista costumam somar **ganhos − gastos do mês**. Isso engana de duas formas:

1. **Regime de caixa distorce o mês.** Pagou o IPVA em janeiro? Janeiro parece prejuízo e os outros meses parecem lucro. Trocou os pneus? O mês da troca afunda.
2. **Custos invisíveis ficam de fora.** Desgaste, depreciação, o rendimento que o dinheiro do carro teria e a taxa do app não aparecem no extrato, mas são reais.

Aqui, cada lançamento carrega uma **regra de rateio** que diz como ele vira custo ao longo do tempo:

| Rateio | Exemplo | Como vira custo |
|---|---|---|
| `na_data` | estacionamento, multa, mercado | tudo na data |
| `periodo` | seguro (12 meses), IPVA (12), parcela do carro (1), celular novo (24) | valor ÷ dias de vigência; no app a pergunta é **"Quanto tempo isso dura?"** |
| `plano` | troca de óleo, pneus, freios | entra só no caixa; o custo vem do **plano de manutenção** (preço ÷ vida útil), para não contar duas vezes |
| `por_km` | itens antigos lançados por km | valor ÷ vida útil em km, conforme o carro roda, até esgotar |
| `consumo` | combustível | pelo método do tanque cheio, nos dias que o tanque cobriu |

Lançamentos podem ser **previstos** (provisões, como a reserva para os próximos pneus): entram na competência, mas não no caixa.

## Lançar rápido: escreva do seu jeito

A tela inicial é uma conversa. Você escreve como falaria e o assistente entende o que der, perguntando só o que faltar, com botões:

| Você escreve | O assistente |
|---|---|
| `abasteci 150 reais, 37,5 litros, rodei 350 km, tanque cheio` | reconhece valor, litros, km e tanque cheio; pergunta só a forma de pagamento |
| `seguro 2400` | pergunta o período (este mês, 12 meses, ano) e divide o valor por dia |
| `pneus 1600` | pergunta a vida útil em km e se é provisão |
| `paguei 45 de estacionamento ontem` | categoria e data reconhecidas; pergunta a conta |
| `iniciar turno uber 52310` / `encerrar turno 52420 ganhei 180 promo 20 e 14 corridas` | abre e fecha o turno com odômetro, ganhos e corridas |
| `encerrar turno 52420 uber 150 99 80 promo 20 18 corridas` | turno Uber + 99: soma o total (R$ 230) e guarda a parte de cada app |

O interpretador (`src/livro_caixa/assistente.py`) usa regras de palavras-chave, sem IA paga: é gratuito, previsível e testado. Antes de salvar, ele mostra um resumo para confirmar.

## Projeções e metas (ciência de dados aplicada)

Cada dia trabalhado vira uma taxa de **lucro operacional por hora** (ganho − combustível − desgaste). A partir delas:

- **Projeção de ganhos**: quanto entra em 5, 10, 20 ou 30 dias de trabalho, ou de hoje até uma data (escolhendo os dias da semana em que vai rodar), já descontando os custos fixos do carro. Mostra o cenário provável e uma faixa conservador–otimista.
- **Meta mensal**: para R$ 4.000 líquidos, quantas horas e quantos dias rodar. Calcula na média ou "com folga" (80% de chance de bater), simula o mês no ritmo atual e mostra quanto encurta concentrando na faixa horária que mais rende.
- A incerteza soma a variação entre dias (n·s²) e a dúvida sobre a média com pouco histórico (n²·s²/k), com t de Student, por isso a faixa estreita conforme os turnos se acumulam. Sem odômetro, o custo por hora é estimado pelas corridas (custo por km ÷ (R$/km × ocupação)). Tudo em `src/livro_caixa/projecao.py`, com testes.

| Projeção | Meta |
|---|---|
| ![Projeção](docs/projecao.png) | ![Meta](docs/meta.png) |

## Resumo da semana: o que sobrou de verdade

No estilo do e-mail semanal da Uber (segunda a domingo, com setas para voltar semanas), mas com o número que o e-mail não mostra: **quanto sobrou** depois de pagar o carro. Os ganhos aparecem por app, com promoções e gorjetas. Os custos são os km dos turnos multiplicados pelo custo por km do dia: combustível (preço ÷ média de km/l dos tanques cheios), desgaste do plano de manutenção e fixos (seguro, parcela, celular, despesas eventuais) diluídos pelos km. Também mostra corridas, horas, sobra por hora, ganho por km rodado, km com passageiro e taxa da Uber, sempre comparando com a semana anterior (até o mesmo dia, se a semana ainda está em andamento). A visão Mês tem a mesma estrutura, e o resultado contábil (caixa x competência) continua ao lado. Modelo: `mart_relatorio_diario`.

![Resumo da semana](docs/resumo_semana.png)

## Uber x 99: qual app paga melhor

Quem roda com os dois apps abertos lança o turno como **Uber + 99** e digita só o total. A 99 não tem relatório para baixar (só a Carteira na tela e o pedido de dados pela LGPD), então a divisão sai por diferença:

1. **Parte da 99 informada** ao encerrar (campo opcional, ou `uber 150 99 80` no Lançar rápido) → Uber = total − 99.
2. **Relatório da Uber importado** → as corridas e promoções da Uber caem no turno pelo horário (com 5 min de folga, e a corrida depois da meia-noite fica no turno da noite) → 99 = total − Uber.
3. Nenhum dos dois → o turno fica de fora da comparação, com aviso e atalho para importar ou corrigir.

**Arquivo "Baixar dados" da 99.** A 99 não tem extrato para exportar, mas o pedido de dados pela LGPD (99 Motorista → Configurações → Privacidade → Baixar dados) manda por e-mail um Excel com senha (código por SMS). O motorista abre, apaga as abas com dados pessoais e salva uma cópia sem senha; o importador lê **só** a aba `order_info`. Dois detalhes descobertos com dados reais:
- os horários vêm no **fuso da China** (DiDi): 18:06 no arquivo é 07:06 em Brasília, e a conversão é feita na leitura;
- `Total fee` é o **valor pago pelo passageiro**; o ganho do motorista não vem por corrida. O dbt estima repartindo a parte da 99 do turno entre as corridas da 99, pela tarifa (`int_corridas_ganho`), e a soma fecha com o turno.

A chave de cada corrida usa o horário do chamado e o valor, porque o Order ID perde dígitos quando o Excel salva em CSV.

**A mesma corrida por dois caminhos.** O PDF semanal da Uber anota a hora do evento, e a página/CSV anota a hora da atividade, então a mesma corrida chegava com chaves diferentes e era contada duas vezes. O importador agora reconhece a corrida por app + dia + ganho com até 90 minutos de diferença, vinda da outra origem, e fica com uma linha só (a do CSV, que tem km e valor pago). O PDF também deixou de ler "Transferido para a conta bancária" como corrida. A migração `007` limpou o que já tinha entrado assim, guardando as linhas removidas em `raw.corridas_descartadas`.

A aba **Painel → 📱 Apps** compara R$ por corrida, bônus (em R$ e em % do ganho), R$ por hora, R$ por km do card e a parte que o app fica, com troféu para quem ganha em cada medida e a evolução semana a semana. Horas não se dividem no turno misto (os dois apps ficam abertos juntos), então o R$ por hora usa só os turnos de um app só. Modelos: `int_turnos_janela`, `int_importados_turno`, `int_turno_apps` e `fct_turno_apps`; a conferência (lançado x relatório) passou a usar a mesma ligação por horário.

![Uber x 99](docs/apps.png)

## Plano de manutenção

Óleo, pneus, freios, correia, bateria: cada item tem preço e vida útil (em km ou meses) e entra no custo por km **desde já**, mesmo antes da troca. Os valores iniciais são referências para um carro popular e são editáveis. Ao **registrar uma troca** (data, valor, odômetro, quantos km vale), o preço real substitui a estimativa, o valor entra no caixa e o app avisa quando a próxima troca estiver a menos de 1.000 km.

![Manutenção](docs/manutencao.png)

## Custos e ofensores

Pareto dos gastos por categoria (competência ou caixa, por centro de custo), quantos itens fazem 80% do total, custo por dia e por km, o que mais mudou em relação ao mês anterior (com o mês corrente esticado para o mesmo número de dias) e os maiores lançamentos do período. O painel do motorista também mostra custos, custo por hora e custo por km ao lado do lucro.

![Custos](docs/custos.png)

## Corrigir lançamentos

Todo registro tem um número curto: `L` lançamento, `T` turno, `C` corrida importada, `P` promoção. A página **Buscar, corrigir e excluir** filtra por texto, tipo, período ou número e exclui com confirmação (o abastecimento leva junto os litros e km). No Lançar rápido: `excluir último abastecimento`, `apagar o seguro` ou `excluir #L12`. As análises são views, então tudo se recalcula na hora. Marcando um turno só, a mesma página abre um formulário para corrigir data, horários, odômetro e ganhos.

**Fuso horário:** Streamlit Cloud e Supabase rodam em UTC. Todo "agora" e "hoje" do app passa por `livro_caixa/relogio.py` (America/Sao_Paulo, configurável em `FUSO_HORARIO`), e cada conexão com o banco faz `set time zone`, para que o `current_date` das views também seja o de Brasília.

## Arquitetura

```mermaid
flowchart LR
    subgraph Entrada
        A[App Streamlit<br/>turnos, abastecimentos,<br/>receitas e despesas]
        B[PDF semanal da Uber]
        C[CSV de corridas<br/>km, minutos, valor pago]
        D[CSV de abastecimentos]
    end
    subgraph Postgres[Postgres · Supabase]
        RAW[(raw<br/>bronze)]
        SILVER[(silver<br/>staging e regras)]
        GOLD[(gold<br/>fatos e marts)]
    end
    A & B & C & D -->|Python| RAW
    RAW -->|dbt| SILVER -->|dbt| GOLD
    GOLD --> P[Painel do motorista]
    GOLD --> R[Resultado do mês]
```

| Camada | Onde | O que tem |
|---|---|---|
| **Bronze** | `database/migrations` → schema `raw` | Lançamentos do livro-caixa e dados operacionais (turnos, abastecimentos, corridas), sem cálculo. Restrições no banco barram dados inválidos (rateio por período sem datas, odômetro que volta). |
| **Silver** | `transform/models/staging`, `intermediate` → schema `silver` | Padronização e regras: ciclos do tanque cheio, km por dia, alocação por período e por km, taxas de custo por dia. |
| **Gold** | `transform/models/marts` → schema `gold` | `fct_turnos`, `fct_corridas` (cascata), `fct_competencia_diaria`, `fct_caixa`, `mart_resultado_mensal`, `mart_composicao_custo_km`, `mart_recomendacao`, `mart_conferencia`. |

A lógica de negócio está em **SQL versionado no dbt**, com testes e documentação. O Python cuida só da ingestão (formulários e leitores de arquivo) e da interface.

### Modelo de dados (bronze)

```mermaid
erDiagram
    CENTROS_CUSTO ||--o{ CATEGORIAS : agrupa
    CATEGORIAS ||--o{ LANCAMENTOS : classifica
    CENTROS_CUSTO ||--o{ LANCAMENTOS : "pertence a"
    CONTAS ||--o{ LANCAMENTOS : "pago com"
    VEICULOS ||--o{ LANCAMENTOS : "custo de"
    LANCAMENTOS ||--o| ABASTECIMENTOS : "dinheiro de"
    VEICULOS ||--o{ ABASTECIMENTOS : abastece
    VEICULOS ||--o{ TURNOS : roda
    MANUTENCAO_PLANO ||--o{ LANCAMENTOS : "troca de"
    MANUTENCAO_PLANO {
        text item
        numeric preco
        numeric vida_km
        numeric vida_meses
        date ultima_troca_data
        numeric ultima_troca_odometro
    }
    LANCAMENTOS {
        date data
        numeric valor
        text tipo "receita ou despesa"
        text status "realizado ou previsto"
        text rateio "na_data, periodo, por_km, consumo, plano"
        date competencia_inicio
        date competencia_fim
        numeric vida_util_km
    }
    TURNOS {
        date data
        text app
        time hora_inicio
        time hora_fim
        numeric odometro_inicio
        numeric odometro_fim
        numeric ganhos_corridas
        numeric promocoes
        numeric ganhos_99
    }
    CORRIDAS {
        date data
        time hora
        text categoria
        numeric ganho
        numeric km
        numeric valor_passageiro
        text chave_unica
    }
```

O livro-caixa é o centro: o abastecimento lançado para o carro é o mesmo lançamento que aparece no resultado da família. Corridas e promoções vêm dos relatórios dos apps e se ligam aos turnos pela data.

## Como os números são calculados

**Visão caixa:** o custo do carro é a parcela do financiamento que você paga. Depreciação e custo de oportunidade ficam desligados (contar os dois seria cobrar o carro duas vezes) e podem ser religados em Ajustes.

| Métrica | Regra |
|---|---|
| Km do carro por dia | Km dos ciclos de tanque cheio nos últimos 90 dias ÷ dias cobertos (pessoal + apps) |
| Combustível por km | Média ponderada dos 3 últimos ciclos de tanque cheio (parciais somam no ciclo seguinte) |
| Manutenção por km | Plano de manutenção: preço ÷ vida útil (km). Itens por tempo (bateria): preço ÷ meses ÷ km por dia. Vale antes mesmo da troca |
| Custos do tempo por km | Seguro, IPVA, parcela, plano de celular (R$ por dia) ÷ km do carro por dia. A parcela do mês anterior segue valendo até a nova ser lançada |
| Eventuais por km | Corretiva, multas, estacionamento, lanche: média por dia dos últimos 90 dias ÷ km por dia |
| **Custo por km** | Soma de tudo acima. Cada km, de corrida ou pessoal, carrega a sua parte, então a fatia dos apps sai sozinha |
| Km por hora | Km dos turnos com odômetro ÷ horas. Estima os km dos turnos sem odômetro |
| Fator do card | (km das viagens + corridas × km até o passageiro) ÷ km dos turnos. O card da Uber já inclui o trecho até o passageiro |
| 🔴 Recusar | Custo variável ÷ fator. Abaixo disso a corrida não paga nem o combustível e o desgaste |
| 🟡 Mínimo | Custo total ÷ fator. Paga o carro inteiro |
| 🟢 Boa | Mínimo + margem por km (parâmetro) |
| 🎯 Boa pela meta | Mínimo + meta de lucro por hora ÷ km por hora ÷ fator |
| Lucro do turno | Ganho + promoções − km do turno × custo por km |
| Uso do carro | Km dos apps (turnos) x km totais (abastecimentos), por mês |

**Atualização sem reiniciar o servidor:** o Streamlit só recarrega sozinho a pasta `app/`. O pacote `src/livro_caixa` é recarregado por `app/atualizacao.py` quando os arquivos mudam (ou na primeira execução de um processo antigo), e a conexão é renovada. Cada tela roda protegida: erro inesperado vira uma mensagem com *Tentar de novo* e o detalhe técnico, sem a tela vermelha; views em recriação ou de versão anterior mostram o passo a passo.

**Desempenho:** as views do dbt viram consultas grandes, e o JIT do Postgres gastava cerca de 1 s compilando cada uma. A conexão do app desliga o JIT (`set jit = off`), e as telas passaram a responder em milissegundos.

A aba *De onde vem o custo por km* mostra cada item com seu valor em R$/km.

## Qualidade de dados

`dbt build` roda modelos e testes juntos (47 nós):

- **Testes genéricos**: chaves únicas, valores aceitos, relacionamentos.
- **Testes singulares** (`transform/tests`): consumo entre 3 e 30 km/L; rateio por período soma exatamente o valor pago; item por km nunca custa mais do que custou; combustível da competência bate com os ciclos; turno entre 0 e 16 horas.
- **Testes unitários do dbt**: tanque parcial acumulando até o cheio; item por km parando na vida útil.
- **pytest**: leitores de arquivo, interpretador do chat, gravação no banco, regras das marts, todas as páginas do app e conversas completas de lançamento (com `streamlit.testing`).
- **Conferência**: o app compara os ganhos lançados nos turnos com os relatórios importados, dia a dia.

## Rodando localmente

Com Docker:

```bash
cp .env.example .env
COMANDO=exemplo docker compose up    # Postgres + migrations + dados fictícios + dbt + app
# abra http://localhost:8501
```

Sem Docker (Postgres 16 já instalado):

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/livro_caixa
PYTHONPATH=src python -m livro_caixa exemplo           # ou "migrar" para começar vazio
cd transform && dbt build --profiles-dir . && cd ..
streamlit run app/streamlit_app.py
```

Documentação e linhagem dos modelos: `cd transform && dbt docs generate --profiles-dir . && dbt docs serve --profiles-dir .`

Testes: `TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres pytest -q` (cria e apaga um banco temporário).

## Publicando (Supabase + Streamlit Community Cloud)

1. Crie um projeto no [Supabase](https://supabase.com). Em *Project Settings → Database*, copie a connection string do **Session pooler**.
2. No GitHub, em *Settings → Secrets and variables → Actions*, cadastre `DATABASE_URL`, `DBT_HOST`, `DBT_USER` e `DBT_PASSWORD`, e a variável `SUPABASE_CONFIGURADO=true`. O workflow **Publicar no Supabase** aplica as migrations, recria as views (`dbt run`, uma por vez: em paralelo, a troca de views com `drop ... cascade` pode dar *deadlock* e deixar o app sem análises) e só depois roda os testes (`dbt test`). Testes de dados como consumo improvável ou turno longo demais são avisos: aparecem também na página **Buscar, corrigir e excluir**.
3. No [Streamlit Community Cloud](https://share.streamlit.io), crie o app apontando para `app/streamlit_app.py` e cole em *Secrets* o conteúdo de `.streamlit/secrets.toml.example` preenchido.
4. No celular, abra o link e use *Adicionar à tela inicial*.

## Dados reais e privacidade

- O sistema **não usa login nem senha das plataformas**. Você baixa os relatórios (drivers.uber.com → Ganhos → Relatórios semanais → Baixar o PDF) e faz o upload.
- O app tem senha (`APP_PASSWORD`). Depois de entrar, um passe assinado com HMAC-SHA256 fica no endereço (`?acesso=...`) e mantém o acesso por 30 dias (`LOGIN_DIAS`), mesmo recarregando a página. Trocar a senha invalida todos os passes. Não compartilhe o endereço com o passe; o botão **Sair** remove.
- O repositório tem apenas **dados fictícios** (`src/livro_caixa/exemplo.py`); o `.gitignore` bloqueia PDFs, a pasta `data/` e arquivos de segredo.

## Decisões de arquitetura

- **Postgres + dbt em vez de cálculo no app**: regras em SQL versionado, testável e documentado; o app só lê as marts.
- **Tudo como view**: com volume pessoal, as views respondem em milissegundos e o painel fica atualizado logo após cada lançamento, sem orquestração. Quando o volume crescer, as marts viram tabelas incrementais e o `dbt build` passa a rodar agendado.
- **Rateio no próprio lançamento**: competência e caixa saem da mesma fonte, sem planilhas paralelas.
- **Chaves de origem**: importar o mesmo relatório duas vezes não duplica nada, e o CSV de corridas completa as corridas que vieram do PDF.

## Próximas fases

- [x] **Entrada rápida no app**: lançamento por conversa com opções guiadas
- [ ] Bot no Telegram (e depois WhatsApp) reaproveitando o mesmo interpretador
- [ ] **Módulo família**: importação de extrato bancário (OFX/CSV), orçamento por categoria e alertas de limite
- [ ] Leitor do relatório da 99 e do arquivo de dados pessoais da Uber (LGPD)
- [ ] Alertas de manutenção por km e versão do pipeline em PySpark/Databricks

## Stack

Python · PostgreSQL (Supabase) · dbt · SQLAlchemy · pandas · Streamlit · Altair · pdfplumber · pytest · Docker · GitHub Actions

---
Feito por **Paulo Victor Matias Ferreira** · [LinkedIn](https://www.linkedin.com/in/pv-matias-ferreira) · [GitHub](https://github.com/Paulo-Victor-Matias)

## Licença

© 2026 Paulo Victor Matias Ferreira. Todos os direitos reservados.
Código público apenas para consulta, como portfólio. Copiar, modificar ou
reutilizar depende de autorização prévia por escrito. Veja [LICENSE](LICENSE).
