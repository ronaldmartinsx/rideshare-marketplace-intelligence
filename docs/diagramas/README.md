# Diagramas da arquitetura

Duas versões do mesmo sistema, no formato que este projeto já usa no `ecommerce-databricks`: o
Mermaid é a fonte, o Excalidraw é o acabamento, o PNG é o que entra no README e no post.

| Versão | Para quem | Mermaid (fonte) | Excalidraw | Imagem |
|---|---|---|---|---|
| **Técnica** | engenharia de dados, avaliação técnica | [arquitetura_tecnica.mmd](arquitetura_tecnica.mmd) | a fazer | a fazer |
| **Negócio** | gestores, recrutadores, quem não é da área | [arquitetura_negocio.mmd](arquitetura_negocio.mmd) | a fazer | a fazer |

O GitHub desenha Mermaid direto no markdown, então as duas já aparecem no README antes do acabamento.

## Como virar desenho com ícones

1. Abra [excalidraw.com](https://excalidraw.com);
2. **Mais ferramentas → Mermaid para Excalidraw**, cole o conteúdo do `.mmd` e clique em **Inserir**;
3. arraste os ícones da Biblioteca por cima das caixas (o layout importado é automático, sem ícones);
4. **Exportar imagem...**, marque **Fundo**, escolha **Escala 2×**, salve o PNG aqui;
5. salve também o `.excalidraw`, que é a versão editável.

## Regras do Mermaid que estes arquivos respeitam

Vêm do `docs/diagramas/README.md` do `ecommerce-databricks`, conferidas lá no conversor:

| Recurso | Resultado |
|---|---|
| Emoji no texto | funciona, e é o jeito de ter ícone direto do Mermaid |
| `classDef` e `style` | funcionam, inclusive em subgraph |
| `-.->` tracejada e `==>` grossa | funcionam |
| `<br/>` | **não funciona**: use rótulo markdown (texto entre crases) e quebre a linha com Enter |
| `_` dentro de rótulo markdown | **some**: por isso nenhum rótulo aqui tem nome de tabela com underscore |
| Cilindro e hexágono | viram retângulo comum |

**Não verificado:** a sintaxe destes dois arquivos não foi renderizada localmente (o `mmdc` pede
Chromium). Ela segue os mesmos construtos dos arquivos que já funcionaram no outro projeto, e o
primeiro render do GitHub confirma.

## Ícones sugeridos

A biblioteca **Data Platform** (Chu Quang Bach), já usada no outro projeto, tem S3 e Delta Lake. Para
AWS, Airflow, dbt e Power BI, procure em [libraries.excalidraw.com](https://libraries.excalidraw.com)
pelos nomes; **não verifiquei** quais existem hoje. Onde não houver ícone, o emoji do próprio
rótulo resolve, que foi a saída usada no `ecommerce-databricks`.
