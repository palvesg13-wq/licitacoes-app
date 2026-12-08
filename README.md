# Licitações - Intermediação

App para Windows que busca licitações municipais abertas no PNCP num raio de 300 km de Itapetinga-BA, ajuda a cotar os itens com fornecedores e no varejo on-line, e calcula o lucro e o lance mínimo.

Veja o [LEIA-ME.md](LEIA-ME.md) para instalar e usar.

## Atualização automática
O app instalado lê `versao.json` neste repositório toda vez que abre e baixa os arquivos que mudaram, conferindo o SHA-256 de cada um. Para publicar uma versão nova:

```
python atualizador.py gerar   # aumenta a versão se algum arquivo mudou
git commit -am "..." && git push
```
