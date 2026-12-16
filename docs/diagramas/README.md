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

## Ícones: qual sai de onde

Conferido no catálogo de [libraries.excalidraw.com](https://libraries.excalidraw.com) em 15/12/2026
(232 bibliotecas no índice). Este projeto tem ícone oficial para quase tudo.

| Biblioteca | Autor | Itens | O que ela resolve aqui |
|---|---|---|---|
| [AWS Architecture Icons](https://libraries.excalidraw.com/libraries/childishgirl/aws-architecture-icons.excalidrawlib) | Anna Pastushko | **249** | **Athena**, **Glue**, **S3**, e o resto da AWS |
| [Data Platform](https://libraries.excalidraw.com/libraries/chuqbach/data-platform.excalidrawlib) | Chu Quang Bach | 33 | **dbt**, **Airflow**, **Iceberg**, S3 Bucket |
| [Microsoft Apps](https://libraries.excalidraw.com/libraries/zesty-lemur/microsoft-apps.excalidrawlib) | Zesty-Lemur | 8 | **Power BI** |
| [Microsoft Fabric Architecture Icons](https://libraries.excalidraw.com/libraries/mwc360/microsoft-fabric-architecture-icons.excalidrawlib) | Miles Cole | 135 | Power BI, Iceberg e AWS S3, se quiser desenhar o equivalente no Fabric lado a lado |

Como adicionar: **Biblioteca** (canto superior direito) → **Procurar bibliotecas** → busque o nome →
**Add to Excalidraw**. Depois é arrastar para cima da caixa.

### Mapa por caixa do diagrama técnico

| Caixa | Ícone | De onde |
|---|---|---|
| TLC de Nova York | 🚕 do próprio rótulo | não há ícone de órgão público |
| Open-Meteo | 🌦️ do próprio rótulo | idem |
| 2 DAGs | **Airflow** | Data Platform |
| Contrato de schema | 🔒 | emoji |
| Manifesto de ingestão | **Iceberg** | Data Platform |
| Bronze | **S3** | AWS Architecture Icons |
| Silver e Gold | **Iceberg** + **dbt** + **Glue** + **Athena** | Data Platform e AWS |
| Previsão (LightGBM) | 🤖 | emoji |
| Power BI | **Power BI** | Microsoft Apps |
| Agente NL2SQL | 💬 | emoji |
| CI no GitHub | 🧪, ou o glifo do GitHub | emoji, ou `assets/icones-terceiros/github.svg` do Bancada |

**Uma armadilha para não cair:** a biblioteca da AWS tem o ícone de **Managed Workflows for Apache
Airflow**. Usar ele aqui seria mentira desenhada, porque o Airflow deste projeto roda local, pelo
Astro CLI ([ADR 0008](../adr/0008-airflow-local-e-credencial.md)). O ícone certo é o do Airflow puro,
da Data Platform.

**Uma decisão sua, que eu não tomo:** o `logos-stack.js` do Bancada diz que ferramenta sem logo livre
fica só com o nome, e que não se deve buscar logo em outro lugar para completar o conjunto (Power BI e
dbt saíram do Simple Icons). O diagrama no Excalidraw é outro artefato, e o `ecommerce-databricks`
usou ícones de biblioteca de terceiro sem problema. Se a regra do Bancada também vale aqui, Power BI e
dbt entram só como nome.
