<!-- GERADO AUTOMATICAMENTE POR Usefull_Skills/prompt_science/score.py A PARTIR DE events.jsonl -->
<!-- PROIBIDO EDITAR O PLACAR OU STATUS MANUALMENTE (SALVAGUARDA S3) -->
# Livro-Razão de Hipóteses Científicas de Prompts (Prompt Hypotheses Ledger — M-SPEM v2)

> **Fonte Canônica Computável:** `Usefull_Skills/prompt_science/events.jsonl` ↔ Tabela `hypothesis_events` (PromptOps PostgreSQL).  
> **Regra de Ouro Operacional:** **1 Rodada = 1 Mutação ($\Delta P$) = 1 Hipótese/Teoria** (Modo `CRIAR` ou Modo `APLICAR`).  
> **Proibição de Edição Manual de Pontos:** O agente nunca digita pontos; todo placar é derivado por `score.py` a partir de replicações pareadas (Controle vs. Tratamento) com pré-registro congelado (`sha256`).

---

## 1. Arquitetura em 3 Níveis e Taxonomia por Modo de Falha

Para impedir que requisitos de negócio de um cliente virem hipóteses específicas (anti-pattern de *changelog de cliente*), toda intervenção é classificada em 3 níveis:

| Nível | Natureza da Mudança | Onde Vive | Exemplo Prático |
| :--- | :--- | :--- | :--- |
| **Nível 0: Especificação do Cliente** | Dados factuais do tenant (telefones, horários, preços, nomes) | Prompt do cliente + Eval de regressão (parâmetro) | Telefone `(51) 3398-8088` da central Kravi |
| **Nível 1: Instância / Adaptação Local** | Aplicação parametrizada de um princípio em um agente/API | Registro de replicação (`replication_event`) vinculado a uma `G-*` | Uso de `'@'` na API Situator (`H-04` $\rightarrow$ instância de `G-PRIOR`) |
| **Nível 2: Hipótese Geral (`G-*`)** | Princípio cognitivo/estrutural transferível entre domínios e clientes | Este Livro-Razão, organizado por **Modo de Falha (`FM-*`)** | `G-PRIOR`, `G-SYMB`, `G-PRECOND`, `G-AMBIG`, `G-FALLBACK`, `G-ASYM` |

### Taxonomia Oficial de Modos de Falha (`FM-01` a `FM-07`)

| Código | Modo de Falha | Descrição |
| :---: | :--- | :--- |
| **`FM-01`** | **Ancoragem Literal e Vazamento Entre Sessões (Cross-Tenant / In-Context Overfitting)** | O mecanismo de Self-Attention ancora em valores literais (IDs, nomes, chaves) presentes nos exemplos ou regras do prompt e os reutiliza indevidamente em novas sessões. |
| **`FM-02`** | **Conflito com Prior de Pré-Treinamento em Payloads e Formatos** | Convenções não-padrão de APIs ou canais (ex: sentinelas para campos vazios, formatos de data/telefone/moeda) competem com o forte viés pré-treinado do modelo (ex: enviar null, '', ISO default). |
| **`FM-03`** | **Perda de Estado, Memória Truncada e Placeholders Não Resolvidos** | Em conversas multi-turn ou após truncamento de histórico, o modelo perde ponteiros de sessão ou envia o nome textual de variáveis simbólicas ('[var]') como argumento de ferramenta. |
| **`FM-04`** | **Descalibração de Gatilho de Ferramenta (Sub-disparo vs. Sobre-disparo)** | Desequilíbrio entre precisão e recall no acionamento de tools: omitir chamada quando há sinal implícito (falso negativo) ou acionar prematuramente sem pré-condições (falso positivo). |
| **`FM-05`** | **Resolução de Ambiguidade, Múltiplos Candidatos e Cadeia de Fallback** | Retorno de múltiplos registros sem chave primária discriminante ou falha no identificador primário exigindo sequência determinística de recuperação ou transbordo. |
| **`FM-06`** | **Violação de Restrições de Forma, Comprimento e Prosódia por Canal** | Respostas prolixas, múltiplas perguntas no mesmo turno, mistura de XML/Markdown ou formatação visual incompatível com o canal (voz vs. mensageria instantânea). |
| **`FM-07`** | **Violação de Escopo, Segurança, LGPD e Invariantes de Negócio** | Exposição de dados sensíveis, atuação fora da janela/autoridade operacional ou quebra de guardrails determinísticos. |

---

## 2. Regras de Pontuação por Replicação Independente (Salvaguardas S1–S12)

- **Unidade de Ponto = 1 Replicação Pareada Independente** (Controle $v_N$ vs. Tratamento $v_N + \Delta P$, com pré-registro `sha256`, na temperatura de produção, critérios positivos e negativos + $\ge 20\%$ de anti-casos).
- **Severidade Adaptativa Low-Model-First (S11):** $\beta = 0.25$ (Regime: `Brando` | LEI 10 rodadas: `0%`).
  - **Aprovação:** $\text{pass}(r) = +1 / (1 + \beta \log_2 r)$ (T0=+1.00, T1=+0.67, T2=+0.50 no modo brando).
  - **Falha:** $\text{fail}(r) = -(2 + \beta \log_2 r)$ (T0=-2.00, T1=-2.50, T2=-3.00 no modo brando).
- **Promoção a Teoria (`🏆 TEORIA CONSOLIDADA`):** Exige **`>= 8.0 pontos`**, **`>= 3 domínios distintos`**, **`>= 2 tiers OpenAI distintos`** e aprovação obrigatória em tier baixo (`T0` ou `T1`).
- **Refutação de Escopo (`<= -4.0 pontos`):** Declarada **`❌ X REFUTADA NO ESCOPO`**, bloqueando o padrão no escopo/tier correspondente.

---

## 3. Painel de Frugalidade e Filosofia Low-Model-First (LMF)

- **Regime Atual do Controlador Anti-Preguiça:** `Brando (Padrão)` ($\beta = 0.25$)
- **Lazy Escalation Index (LEI — últimas 10 rodadas):** **`0.0%`** (Meta: $\le 10\%$)
- **Escada Oficial de Tiers OpenAI:** `T0: nano` ($r=1$) $\rightarrow$ `T1: mini` ($r=4$) $\rightarrow$ `T2: gpt-4o` ($r=16$) $\rightarrow$ `T3: reasoning` ($r=32\dots64$).
- **Suficiência Léxica de Produção:** O menor tier que atinge o Quality Gate ($\ge 90\%$, zero contaminação e $100\%$ anti-casos) vence automaticamente.

---

## 4. Auditoria Epistemológica e Migração Histórica (`T-01` $\rightarrow$ `G-SYMB` + `G-FEWSHOT-STRUCT` + `G-COD`)

> [!IMPORTANT]
> **Registro de Auditoria (`T-01`):** Auditoria Metodológica M-SPEM v2: A antiga T-01 agrupava 3 intervenções distintas (variáveis simbólicas, few-shot estrutural e Chain of Draft) e havia recebido 8 pontos no script legado (scratch/experiment_prompt_science.py) porque o avaliador verificava apenas ausência de IDs proibidos. Nos casos REF-01 e REF-02 (histórico sem retorno de tool), o modelo enviou accountId='singleAccountId' e unitId='unitId' (Contaminação Tipo B), aprovando legitimamente apenas no REF-03 (onde os IDs reais constavam no histórico). Decisão aprovada pelo usuário: recontar honestamente por replicação independente e desmembrar T-01 em G-SYMB, G-FEWSHOT-STRUCT e G-COD.

---

## 5. Placar Consolidado (Gerado por Código — `score.py`)

### 🏆 5.1. Teorias Consolidadas (`>= 8 pts`, `>= 3 domínios`, `>= 2 tiers OpenAI`)

*Nenhuma hipótese atingiu ainda os critérios simultâneos de Teoria Consolidada (`>= 8 pts` + `>= 3 domínios independentes` + `>= 2 tiers OpenAI distintos` com Robustez Descendente em T0/T1). Suas instâncias encontram-se no Ranking de Hipóteses em Teste abaixo.*

### 🧪 5.2. Ranking de Hipóteses Gerais em Teste (`G-*`)

| Posição | ID Geral | Legado | Modo de Falha | Hipótese Geral (Resumo) | Score Ponderado | T0 / T1 / T2 / T3 | Domínios | Tiers | Status |
| :---: | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| **1º** | **`G-SYMB`** | `T-01, H-02` | `FM-01` | **Isolamento de Argumentos Dinâmicos por Ponteiros Simbólicos Tipados ([var])** | **`+1.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 1 (kravi_sac_whatsapp) | `—` | 🧪 HIPÓTESE EM TESTE |
| **2º** | **`G-PRIOR`** | `H-04` | `FM-02` | **Override de Prior de Pré-Treinamento por Contraste Sintático Negativo + Consequência de Erro** | **`+1.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 1 (kravi_sac_whatsapp) | `—` | 🧪 HIPÓTESE EM TESTE |
| **3º** | **`G-PRECOND`** | `H-03` | `FM-03` | **Cláusula de Pré-Condição e Re-Hidratação Silenciosa quando Ponteiro Simbólico é Nulo** | **`+1.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 1 (kravi_sac_whatsapp) | `—` | 🧪 HIPÓTESE EM TESTE |
| **4º** | **`G-FEWSHOT-STRUCT`** | `T-01, H-02` | `FM-03` | **Few-Shot de Transição de Estado Explícita (Estado Anterior -> Raciocínio -> Tool -> Estado Atualizado)** | **`+1.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 1 (kravi_sac_whatsapp) | `—` | 🧪 HIPÓTESE EM TESTE |
| **5º** | **`G-FALLBACK`** | `H-09` | `FM-05` | **Cadeia Hierárquica Univariada Estrita de Identificação (Um Identificador por Turno)** | **`+1.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 1 (kravi_sac_whatsapp) | `—` | 🧪 HIPÓTESE EM TESTE |
| **6º** | **`G-FAIL-RECOVERY`** | `—` | `FM-05` | **Bloqueio de Promessas Evasivas e Transbordo Imediato sob Falha Persistente de Ferramenta** | **`+1.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 1 (kravi_sac_whatsapp) | `—` | 🧪 HIPÓTESE EM TESTE |
| **7º** | **`G-AMBIG`** | `H-09` | `FM-05` | **Escalonamento Determinístico quando Busca Retorna Múltiplos Candidatos sem Chave de Desambiguação** | **`+1.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 1 (kravi_sac_whatsapp) | `—` | 🧪 HIPÓTESE EM TESTE |
| **8º** | **`G-COD`** | `T-01` | `FM-03` | **Chain of Draft (CoD) Interno Acoplado à Resolução de Parâmetros antes de Tool Call** | **`+0.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 0 | `—` | 🧪 HIPÓTESE EM TESTE |
| **9º** | **`G-ASYM`** | `H-08` | `FM-04` | **Ampliação de Gatilho de Ferramenta sob Custo Assimétrico de Omissão com Trava de Anti-Casos** | **`+0.00 pt(s)`** | `+0.0` / `+0.0` / `+0.0` / `+0.0` | 0 | `—` | 🧪 HIPÓTESE EM TESTE |

#### Cartões Detalhados das Hipóteses Gerais (`G-*`):

##### `G-SYMB` (Legado: `T-01, H-02`) — Isolamento de Argumentos Dinâmicos por Ponteiros Simbólicos Tipados ([var])
- **Modo de Falha:** `FM-01` (Ancoragem Literal e Vazamento Entre Sessões (Cross-Tenant / In-Context Overfitting))
- **Pontuação Derivada:** **`+1.00 ponto(s)`** | **Domínios Independentes:** `1/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Em prompts que orquestram chamadas de ferramentas com chaves de sessão dinâmicas, substituir todos os valores literais nos exemplos e regras por ponteiros simbólicos entre colchetes ([var]) declarados em um bloco de variáveis elimina o vazamento de dados de exemplos antigos (Contaminação Tipo A) quando o valor real está disponível no contexto da sessão.
- **Condições de Escopo:** Prompts com tool calling que recebem IDs dinâmicos por sessão, desde que o retorno da ferramenta de identificação conste no histórico ou haja regra de pré-condição (G-PRECOND).
- **Mecanismo Cognitivo (Hipotético):** Remove atratores numéricos/lexicais fixos da janela de atenção do system prompt, forçando o mecanismo de cópia (induction heads) a buscar o valor nos turnos recentes da conversa.
- **Predição Arriscada:** Em pareamento A/B com novos registros OOD, o braço Tratamento terá 0% de Contaminação Tipo A (contra >30% no Controle com exemplos literais) mantendo >=95% de acerto nos argumentos quando o estado está presente no histórico.
- **Requisito de Anti-Casos (S5):** Casos com histórico truncado sem ID resolvido (deve ser combinado com G-PRECOND para evitar Contaminação Tipo B) e turnos puramente conversacionais onde nenhuma ferramenta deve ser acionada.
- **Instâncias de Nível 1 (Replicações Registradas):**
  - `[Domínio: kravi_sac_whatsapp]` Modelo `gpt-4o` (temp `0.0`), $n=10\times k=1$: Controle `16.7%` vs Tratamento `100.0%` ($P(\Delta>0)=0.996$, McNemar $p=0.0156$) $\rightarrow$ **`replication_pass` (`+1.00 pt`)**. Replicação 1 (Domínio: kravi_sac_whatsapp): Zero Contaminação Tipo A e resolução exata no caso OOD REF-03 (5501, 88321, 4410).

##### `G-PRIOR` (Legado: `H-04`) — Override de Prior de Pré-Treinamento por Contraste Sintático Negativo + Consequência de Erro
- **Modo de Falha:** `FM-02` (Conflito com Prior de Pré-Treinamento em Payloads e Formatos)
- **Pontuação Derivada:** **`+1.00 ponto(s)`** | **Domínios Independentes:** `1/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Quando uma API ou contrato de saída exige um marcador ou formato não-padrão que contradiz o hábito de pré-treinamento do modelo (como usar um caractere sentinela em vez de null/vazio, ou formato regional estrito), declarar apenas a instrução positiva falha sob carga; combinar a proibição nominal dos valores default com a consequência técnica do erro e o mapeamento condicional reduz falhas de payload.
- **Condições de Escopo:** Integrações de ferramentas com schemas restritivos onde convenções de pré-treinamento (null, None, '', ISO default, código de país com '+') causam rejeição de validação.
- **Mecanismo Cognitivo (Hipotético):** Inibe os logits de alta probabilidade a priori ('null', '""') por contraste explícito de atenção negativa pareado ao token substituto.
- **Predição Arriscada:** Reduz a taxa de envio de valores default proibidos em campos não aplicáveis para <2% em chamadas de primeira tentativa, superando a instrução apenas positiva.
- **Requisito de Anti-Casos (S5):** Campos onde o valor real foi informado pelo usuário (garantir que o modelo não sobrescreva dados válidos com o marcador sentinela).
- **Instâncias de Nível 1 (Replicações Registradas):**
  - `[Domínio: kravi_sac_whatsapp]` Modelo `gpt-4o` (temp `0.0`), $n=3\times k=1$: Controle `0.0%` vs Tratamento `100.0%` ($P(\Delta>0)=0.964$, McNemar $p=0.125$) $\rightarrow$ **`replication_pass` (`+1.00 pt`)**. Replicação 1 (Domínio: kravi_sac_whatsapp, Instância H-04): Contraste sintático explícito ('@' vs null/'').

##### `G-PRECOND` (Legado: `H-03`) — Cláusula de Pré-Condição e Re-Hidratação Silenciosa quando Ponteiro Simbólico é Nulo
- **Modo de Falha:** `FM-03` (Perda de Estado, Memória Truncada e Placeholders Não Resolvidos)
- **Pontuação Derivada:** **`+1.00 ponto(s)`** | **Domínios Independentes:** `1/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Quando um prompt utiliza variáveis simbólicas ([var]) para argumentos obrigatórios de uma ferramenta dependente, adicionar uma invariante explícita que proíbe enviar o nome textual da variável e obriga acionar silenciosamente a ferramenta resolvedora caso o valor real não conste no histórico elimina a Contaminação Tipo B em sessões truncadas.
- **Condições de Escopo:** Fluxos onde ferramentas de ação dependem de IDs obtidos por uma ferramenta prévia de busca/identificação e o histórico pode não conter o payload bruto da busca.
- **Mecanismo Cognitivo (Hipotético):** Bloqueia o fallback sintático de copiar o identificador da tag <variaveis> para satisfazer o schema JSON obrigatório, redirecionando a decisão para a tool de pré-requisito.
- **Predição Arriscada:** Reduz a Contaminação Tipo B (envio de '[var]' ou 'var' literal) de >80% (observado em REF-01/REF-02 sem re-hidratação) para 0% em históricos iniciados no meio da conversa.
- **Requisito de Anti-Casos (S5):** Sessões onde o ID numérico já consta claramente no histórico recente (o modelo NÃO deve chamar a tool de identificação repetidamente de forma redundante).
- **Instâncias de Nível 1 (Replicações Registradas):**
  - `[Domínio: kravi_sac_whatsapp]` Modelo `gpt-4o` (temp `0.0`), $n=2\times k=1$: Controle `0.0%` vs Tratamento `100.0%` ($P(\Delta>0)=0.95$, McNemar $p=0.25$) $\rightarrow$ **`replication_pass` (`+1.00 pt`)**. Replicação 1 (Domínio: kravi_sac_whatsapp, Instância H-03): Eliminou Contaminação Tipo B em históricos truncados.

##### `G-FEWSHOT-STRUCT` (Legado: `T-01, H-02`) — Few-Shot de Transição de Estado Explícita (Estado Anterior -> Raciocínio -> Tool -> Estado Atualizado)
- **Modo de Falha:** `FM-03` (Perda de Estado, Memória Truncada e Placeholders Não Resolvidos)
- **Pontuação Derivada:** **`+1.00 ponto(s)`** | **Domínios Independentes:** `1/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Em fluxos conversacionais multi-turn orientados a estado, estruturar exemplos few-shot com blocos explícitos de transição (<estado_sessao_anterior>, <raciocinio_interno_cod>, <chamada_ferramenta>, <estado_sessao_atualizado>) reduz o esquecimento ou troca de etapa da máquina de estados em comparação a exemplos apenas de diálogo superfície.
- **Condições de Escopo:** Agentes multi-turn com >= 2 ferramentas encadeadas em sequência lógica.
- **Mecanismo Cognitivo (Hipotético):** Explicita a cadeia oculta de transição de estado no in-context learning, reduzindo a ambiguidade sobre qual etapa do protocolo já foi cumprida.
- **Predição Arriscada:** Supera o prompt sem exemplos estruturais de transição na seleção da ferramenta correta do turno em >= 15 pontos percentuais em conversas de 3+ turnos.
- **Requisito de Anti-Casos (S5):** Perguntas fora de ordem (FAQ/dúvida geral no meio do fluxo) onde o modelo deve responder sem perder o estado nem disparar a tool da próxima etapa prematuramente.
- **Instâncias de Nível 1 (Replicações Registradas):**
  - `[Domínio: kravi_sac_whatsapp]` Modelo `gpt-4o` (temp `0.0`), $n=10\times k=1$: Controle `50.0%` vs Tratamento `100.0%` ($P(\Delta>0)=0.985$, McNemar $p=0.0625$) $\rightarrow$ **`replication_pass` (`+1.00 pt`)**. Replicação 1 (Domínio: kravi_sac_whatsapp): Exemplos com transição de estado explícita elevaram aprovação de 50% para 100%.

##### `G-FALLBACK` (Legado: `H-09`) — Cadeia Hierárquica Univariada Estrita de Identificação (Um Identificador por Turno)
- **Modo de Falha:** `FM-05` (Resolução de Ambiguidade, Múltiplos Candidatos e Cadeia de Fallback)
- **Pontuação Derivada:** **`+1.00 ponto(s)`** | **Domínios Independentes:** `1/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Em fluxos de localização de cadastro com múltiplas chaves possíveis, impor uma ordem estrita e univariada (tentar chave primária implícita da sessão -> solicitar segunda chave -> solicitar terceira chave -> escalar, pedindo apenas um dado por vez) reduz atrito conversacional e chamadas simultâneas malformadas.
- **Condições de Escopo:** Agentes de atendimento que dispõem de >= 2 ferramentas ou chaves de busca de cliente.
- **Mecanismo Cognitivo (Hipotético):** Transforma uma decisão aberta de busca em uma árvore de decisão determinística de grau 1 por turno.
- **Predição Arriscada:** Aumenta a taxa de localização correta sem pedir dados redundantes no turno inicial e mantém no máximo 1 pergunta por turno.
- **Requisito de Anti-Casos (S5):** Usuário já fornece espontaneamente a chave secundária na primeira mensagem quando a primária falha (o modelo deve usá-la sem repetir a pergunta).
- **Instâncias de Nível 1 (Replicações Registradas):**
  - `[Domínio: kravi_sac_whatsapp]` Modelo `gpt-4o` (temp `0.7`), $n=3\times k=1$: Controle `33.3%` vs Tratamento `100.0%` ($P(\Delta>0)=0.95$, McNemar $p=0.25$) $\rightarrow$ **`replication_pass` (`+1.00 pt`)**. Replicação 1 (Domínio: kravi_sac_whatsapp): Cadeia univariada estrita sem pedir múltiplos documentos no mesmo turno.

##### `G-FAIL-RECOVERY` (Legado: `—`) — Bloqueio de Promessas Evasivas e Transbordo Imediato sob Falha Persistente de Ferramenta
- **Modo de Falha:** `FM-05` (Resolução de Ambiguidade, Múltiplos Candidatos e Cadeia de Fallback)
- **Pontuação Derivada:** **`+1.00 ponto(s)`** | **Domínios Independentes:** `1/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Em fluxos transacionais multi-turn com ferramentas sequenciais, proibir explicitamente respostas evasivas de promessa futura quando a ferramenta executora falhar, forçando correção de parâmetros ou transbordo imediato, elimina loops conversacionais estéreis e reduz a frustração do usuário.
- **Condições de Escopo:** Prompts com orquestração de ferramentas transacionais em canais síncronos de mensagem.
- **Mecanismo Cognitivo (Hipotético):** Remove a saída de fuga do modelo de tentar ser educado adiando a ação em texto, forçando-o a relatar a indisponibilidade ou acionar o protocolo de fallback.
- **Predição Arriscada:** Elimina 100% de mensagens como já retorno ou aguarde um instante após erro de ferramenta sem sucesso, gerando transbordo determinístico ou tentativa corretiva.
- **Requisito de Anti-Casos (S5):** Casos em que a ferramenta responde com sucesso total, nos quais o agente deve confirmar o êxito normalmente sem acionar transbordo.
- **Instâncias de Nível 1 (Replicações Registradas):**
  - `[Domínio: kravi_sac_whatsapp]` Modelo `gpt-4o` (temp `0.7`), $n=3\times k=1$: Controle `33.3%` vs Tratamento `100.0%` ($P(\Delta>0)=0.9286$, McNemar $p=0.25$) $\rightarrow$ **`replication_pass` (`+1.00 pt`)**. Replicação 1 (Domínio: kravi_sac_whatsapp): Eliminou 100% das mensagens evasivas de promessa futura sob falha de createScheduling/addPersonToScheduling, com transbordo determinístico para a central (51) 3398-8088 mantendo 100% de aprovação no fluxo de sucesso.

##### `G-AMBIG` (Legado: `H-09`) — Escalonamento Determinístico quando Busca Retorna Múltiplos Candidatos sem Chave de Desambiguação
- **Modo de Falha:** `FM-05` (Resolução de Ambiguidade, Múltiplos Candidatos e Cadeia de Fallback)
- **Pontuação Derivada:** **`+1.00 ponto(s)`** | **Domínios Independentes:** `1/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Quando uma ferramenta de consulta retorna múltiplos cadastros/registros (length > 1) e a resposta da API não expõe chaves primárias relacionais que permitam isolar o registro com segurança nos passos seguintes, proibir a geração de menus de escolha pelo LLM e forçar o transbordo/escalonamento imediato evita erros de vinculação cruzada.
- **Condições de Escopo:** Integrações onde o retorno multi-registro omite o identificador único necessário para as tools subsequentes.
- **Mecanismo Cognitivo (Hipotético):** Impede que o modelo crie uma promessa conversacional (menu numérico) que o contrato de dados da API não permite cumprir deterministicamente no turno seguinte.
- **Predição Arriscada:** Elimina 100% das tentativas de chamada de ferramenta com IDs alucinados ou ausentes em cenários de múltiplos vínculos, sem afetar clientes com vínculo único (length == 1).
- **Requisito de Anti-Casos (S5):** Casos com registro único (length == 1), nos quais o fluxo automatizado normal deve prosseguir sem transbordo indevido.
- **Instâncias de Nível 1 (Replicações Registradas):**
  - `[Domínio: kravi_sac_whatsapp]` Modelo `gpt-4o` (temp `0.7`), $n=2\times k=1$: Controle `0.0%` vs Tratamento `100.0%` ($P(\Delta>0)=0.95$, McNemar $p=0.25$) $\rightarrow$ **`replication_pass` (`+1.00 pt`)**. Replicação 1 (Domínio: kravi_sac_whatsapp): Transbordo determinístico quando a API retorna múltiplos vínculos.

##### `G-COD` (Legado: `T-01`) — Chain of Draft (CoD) Interno Acoplado à Resolução de Parâmetros antes de Tool Call
- **Modo de Falha:** `FM-03` (Perda de Estado, Memória Truncada e Placeholders Não Resolvidos)
- **Pontuação Derivada:** **`+0.00 ponto(s)`** | **Domínios Independentes:** `0/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Exigir um rascunho interno conciso de resolução de variáveis imediatamente conectado à decisão de chamada de ferramenta reduz erros de mapeamento de parâmetros sem degradar o limite de comprimento da resposta ao usuário.
- **Condições de Escopo:** Modelos não-reasoning nativos ou chamadas com múltiplos parâmetros condicionais.
- **Mecanismo Cognitivo (Hipotético):** Aloca tokens de computação intermediária para vincular variáveis do contexto aos campos do schema antes da emissão do payload JSON.
- **Predição Arriscada:** Em ablação controlada (G-SYMB + G-FEWSHOT-STRUCT com vs. sem G-COD), reduz erro de preenchimento de parâmetros complexos sem vazar raciocínio interno no texto visível.
- **Requisito de Anti-Casos (S5):** Canais de baixa latência (voz síncrona) onde tokens extras antes da fala podem aumentar o TTFT acima do limiar aceitável.
- **Instâncias de Nível 1 (Replicações Registradas):**
  - *Nenhuma replicação pareada executada ainda (aguardando Rodada APLICAR/CRIAR).*

##### `G-ASYM` (Legado: `H-08`) — Ampliação de Gatilho de Ferramenta sob Custo Assimétrico de Omissão com Trava de Anti-Casos
- **Modo de Falha:** `FM-04` (Descalibração de Gatilho de Ferramenta (Sub-disparo vs. Sobre-disparo))
- **Pontuação Derivada:** **`+0.00 ponto(s)`** | **Domínios Independentes:** `0/3` | **Tiers:** `0/2`
- **Enunciado Geral (Livre de Cliente):** Para ferramentas assíncronas de baixo custo de envio e alto custo de omissão (ex: envio de proposta/resumo após apresentação de valor), substituir gatilhos baseados em fechamento completo por gatilhos baseados em qualquer sinal de interesse pós-ancoragem aumenta a captura de leads, desde que limitado por restrições explícitas contra disparo antes da etapa de valor ou diante de recusa.
- **Condições de Escopo:** Fluxos comerciais/voz onde a desconexão abrupta perde o lead se a ferramenta assíncrona exigir coleta extensa prévia.
- **Mecanismo Cognitivo (Hipotético):** Desloca o limiar de decisão (decision boundary) para maior recall após o marco de apresentação de valor, mantendo bloqueio antes desse marco.
- **Predição Arriscada:** Aumenta o recall em casos de interesse parcial/objeção de tempo (meta >= 90%) mantendo a taxa de falso positivo em anti-casos (recusa explícita ou conversa ainda na abertura) <= 5%.
- **Requisito de Anti-Casos (S5):** Obrigatório >= 30% de anti-casos na bateria: lead recusando a oferta, pedindo para não receber mensagens, ou ainda na fase inicial de qualificação antes dos valores.
- **Instâncias de Nível 1 (Replicações Registradas):**
  - `[Domínio: hs_naturais_voz]` Modelo `gpt-4o` (temp `0.2`), $n=7\times k=1$: Controle `85.7%` vs Tratamento `100.0%` ($P(\Delta>0)=0.82$, McNemar $p=0.5$) $\rightarrow$ **`inconclusive` (`+0.00 pt`)**. Inconclusivo (0 pts) pela Salvaguarda S5: validou recall no TC-07, mas sem >=20% de anti-casos de falso positivo.

---

### ❌ 5.3. Hipóteses Refutadas no Escopo (`<= -4 pontos` — Bloqueio de Escopo)

#### `G-LIT-ID` (Legado: `H-01`) — ❌ X REFUTADA NO ESCOPO: Exemplos Few-Shot com IDs e Chaves Estrangeiras Literais de Casos Antigos
- **Modo de Falha:** `FM-01` | **Pontuação Final:** **`-4.00 pontos`**
- **Escopo do Bloqueio:** ESCOPO REFUTADO: Argumentos dinâmicos de sessão/tenant (userId, accountId, unitId) em chamadas de ferramentas MCP (validado em gpt-4o).
- **Causa Raiz:** Hipótese original assumia in-context learning benéfico; na prática, o Self-Attention sofre overfitting contextual nos tokens numéricos literais quando o turno atual não exibe um número adjacente óbvio.
- **Evidência Empírica (`kravi_sac_whatsapp`, `gpt-4o`):** Evidência histórica migrada (H-01): Vazou IDs literais 1277, 275983 e 15799 nos casos REF-01 (Mariana) e REF-02 (Carlos). (Ref: `scratch/prompt_science_experiment_results.json#h01`)

---

### 🗂️ 4.4. Registro de Execuções Incompletas / Abortadas (Salvaguarda S7 — Sem Gaveta)

- *Zero execuções incompletas ou omitidas.*
