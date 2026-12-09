# Licitações - Intermediação

App para Windows que busca licitações municipais abertas no PNCP num raio de 300 km de Itapetinga-BA, ajuda a cotar os itens com fornecedores e no varejo on-line, e calcula o lucro e o lance mínimo. A aba **Mercado Eletrônico (B2B)** faz a mesma análise para cotações de empresas privadas do ME, importadas da planilha do portal ou digitadas.

Veja o [LEIA-ME.md](LEIA-ME.md) para instalar e usar.

## Atualização automática
O app instalado lê `versao.json` neste repositório toda vez que abre e baixa os arquivos que mudaram, conferindo o SHA-256 de cada um. Para publicar uma versão nova:

```
python atualizador.py gerar   # aumenta a versão se algum arquivo mudou
git commit -am "..." && git push
```

## Integrações

| Serviço | Para quê | Autenticação | Custo |
|---|---|---|---|
| PNCP, API de consulta (`pncp.gov.br/api/consulta/v1`) | licitações abertas, detalhes | nenhuma | grátis (lenta: ~30 s por página) |
| PNCP, API pública (`pncp.gov.br/api/pncp/v1`) | itens, arquivos, resultados | nenhuma | grátis |
| PNCP, busca (`pncp.gov.br/api/search`) | histórico de preços pagos por outras prefeituras | nenhuma | grátis |
| Mercado Eletrônico (ME) | cotações de empresas privadas (B2B) | login do fornecedor no portal do ME; a API exige credenciais criadas no portal | o app não acessa o ME: importa a planilha exportada do portal ou dados digitados |
| Anthropic (Claude) | ler edital, buscar fornecedores e preços | chave da API, guardada só no banco local (Configurações) | pago por uso; limite mensal no app |

Nenhuma variável de ambiente é obrigatória. A chave da API nunca vai para o GitHub (`dados/` está no `.gitignore`).

A API de pesquisa de preços do Compras.gov.br (`dadosabertos.compras.gov.br/modulo-pesquisa-preco`) foi avaliada.
Ela exige o código CATMAT do item, que os itens de prefeituras no PNCP quase nunca trazem (`catalogoCodigoItem` vazio).
Por isso o app usa os resultados do próprio PNCP como histórico de preços.
