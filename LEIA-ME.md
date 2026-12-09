# App de licitações para revenda (Itapetinga + 300 km)

O app procura licitações municipais com propostas abertas no PNCP (Portal Nacional de Contratações Públicas) num raio de 300 km de Itapetinga-BA. Ele ajuda a achar fornecedores para os itens, monta o pedido de orçamento sem citar a licitação e calcula se o negócio dá lucro.

## Como abrir (Windows)
1. Copie a pasta `licitacoes-app` para o computador, por exemplo em Documentos.
2. Dê dois cliques em `iniciar.bat`.
   - Se o Python não estiver instalado, o script instala pelo winget. Depois feche a janela e abra o `iniciar.bat` de novo.
   - Na primeira vez ele baixa as bibliotecas, o que leva de 1 a 3 minutos.
3. O app abre no navegador (http://localhost:8501). Deixe a janela preta aberta enquanto usa.

## Como usar
1. **⚙️ Configurações:** preencha o nome da empresa e o contato, que vão no pedido de orçamento, e revise as premissas: imposto, deságio do lance, margem mínima, custo fixo e prazo de pagamento. Clique em Salvar.
2. **1. Buscar licitações:** clique em *Atualizar licitações do PNCP*. Leva de 5 a 15 minutos, porque o PNCP é lento. Depois use as palavras-chave e as exclusões para filtrar, e clique numa linha para escolher a licitação.
3. **2. Analisar e cotar:**
   - *Carregar itens e documentos* traz os itens, o valor de referência de cada um e o edital em PDF.
   - Marque os itens que quer cotar.
   - *Buscar fornecedores com IA* exige a chave da API da Anthropic. Sem ela, use os links de busca no Google e no Google Maps.
   - **Para cotar todos os itens de uma vez:** use *Abrir um e-mail para os N fornecedores*, que vai em cópia oculta, e anexe a *planilha de cotação*. O fornecedor preenche o preço de todos os itens e devolve. O app não envia nada sozinho.
   - Em *Orçamentos recebidos*, escolha o fornecedor e importe a planilha preenchida, ou digite os preços na tabela de todos os itens. Informe o frete do pedido e clique em *Salvar orçamento de todos os itens*. O frete é dividido entre os itens conforme o valor.
   - **Preço automático no varejo:** com a chave da API da Anthropic configurada, o botão *Buscar preços dos N itens automaticamente* pesquisa Amazon, Mercado Livre, Magalu e outras lojas. Ele mostra o preço de cada oferta, e clicar no preço abre a página do produto. O botão *Usar o menor preço de cada item como orçamento* lança esses preços no cálculo. Custo estimado: de R$ 0,30 a R$ 1,00 por item com o Opus, e menos com o Sonnet ou o Haiku (escolha em Configurações).
   - Sem chave, para ter um preço de referência no varejo, abra a seção *Preço de referência no varejo*. Ela traz links de busca na Amazon, no Mercado Livre e no Magalu para cada item. Lance o menor preço que achar com o fornecedor "Amazon", "Mercado Livre" ou "Magalu".
   - O comparativo mostra o preço de cada fornecedor por item e marca o menor, que é o que entra no cálculo.
   - Com os orçamentos registrados, O app calcula a receita com deságio, os impostos, o frete, o capital de giro, o lucro e a margem. Também calcula o **lance mínimo** de cada item, que é o menor preço que ainda dá a margem que você definiu.

## Módulos
- **🏠 Painel:** mostra as oportunidades encontradas, as que estão em análise, as viáveis e o lucro potencial. Cada oportunidade aparece num cartão classificado como 🟢 viável, 🟡 arriscado, 🔴 inviável ou ⚪ falta cotar, e há uma área de acompanhamento.
- **Leitura do edital com IA:** baixa o edital do PNCP e extrai prazo, local de entrega, pagamento, habilitação, especificação de cada item, exigência de amostra e riscos para quem revende. Os riscos entram na classificação.
- **Custo máximo de aquisição:** para cada item, mostra o mais caro que você pode pagar e ainda ter a margem mínima, mesmo antes de cotar.
- **Quanto outras prefeituras pagaram:** busca no PNCP licitações já encerradas com itens parecidos e mostra o preço vencedor e o deságio típico.
- **Acompanhamento:** ligue "Acompanhar esta licitação" e use "Verificar novidades" no Painel. O app avisa sobre prazo perto do fim, documentos novos (esclarecimentos, impugnações, retificações), mudança de situação e resultado, com vencedor e preço.

- **Lista com nota (1. Buscar):** cada licitação recebe uma nota de 0 a 100, que considera dispensa ou pregão, distância, valor, prazo, se parece produto ou serviço e seus produtos de interesse. A lista mostra também os dias até encerrar e a plataforma da disputa. O botão *Pré-analisar as 10 melhores* baixa os itens de uma vez, sem usar IA.
- **Memória de preços (🧠):** quando um item parecido já foi cotado em outra licitação, o preço aparece de novo, sem custo.
- **📚 Como funciona:** guia rápido de dispensa, pregão, registro de preços, ME/EPP e documentos.

## Antes de disputar
- Para participar de licitação, você precisa de **CNPJ** com CNAE de comércio compatível com os itens. Também precisa das **certidões de habilitação**: Receita Federal/PGFN, FGTS, Trabalhista (CNDT), estadual e municipal. Muitos editais pedem ainda balanço ou atestado de capacidade técnica.
- Cadastre-se no **SICAF** e na plataforma de pregão indicada no edital (Compras.gov.br, BLL, Licitanet, Portal de Compras Públicas e outras).
- Leia o edital: prazo de entrega, amostras, garantia, local de entrega e multas. O app não substitui essa leitura.
- Peça ao fornecedor um orçamento com validade de 60 dias ou mais. Entre a disputa e o empenho pode passar mais de um mês.
- Nas atas de registro de preços (SRP), a prefeitura não é obrigada a comprar toda a quantidade.

## Arquivos
- `app.py`: telas do app (Streamlit)
- `pncp.py`: consulta à API pública do PNCP e filtro por distância
- `fornecedores.py`: pedido de orçamento, links de busca e busca com IA
- `viabilidade.py`: cálculo de lucro e lance mínimo
- `dados/municipios.csv`: coordenadas dos municípios (base pública kelvins/municipios-brasileiros)
- `dados/app.db`: seus dados salvos, criado no primeiro uso
