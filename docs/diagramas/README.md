# Diagramas da arquitetura

Duas versões do mesmo sistema. O `.excalidraw` é **gerado por código**, com os ícones oficiais já
posicionados; o `.mmd` é a mesma arquitetura em Mermaid, que o GitHub desenha sozinho no markdown.

| Versão | Para quem | Excalidraw (com ícones) | Mermaid | Imagem |
|---|---|---|---|---|
| **Técnica** | engenharia de dados, avaliação técnica | [arquitetura_tecnica.excalidraw](arquitetura_tecnica.excalidraw) | [arquitetura_tecnica.mmd](arquitetura_tecnica.mmd) | [arquitetura_tecnica.png](arquitetura_tecnica.png) |
| **Negócio** | gestores, recrutadores, quem não é da área | [arquitetura_negocio.excalidraw](arquitetura_negocio.excalidraw) | [arquitetura_negocio.mmd](arquitetura_negocio.mmd) | [arquitetura_negocio.png](arquitetura_negocio.png) |

![Arquitetura técnica](arquitetura_tecnica.png)

![A mesma coisa, para quem não é da área](arquitetura_negocio.png)

## Como gerar

```bash
python3 scripts/diagramas/gerar.py
```

O script baixa as bibliotecas de ícones uma vez para `docs/diagramas/.bibliotecas/` (fora do Git) e
escreve os dois `.excalidraw`. **O layout é uma grade**: cada caixa declara coluna e linha em
[`scripts/diagramas/gerar.py`](../../scripts/diagramas/gerar.py), e o resto é conta. Mudar o desenho
é mudar a tabela de caixas, não arrastar retângulo.

Quem monta os elementos é [`scripts/diagramas/excalidraw.py`](../../scripts/diagramas/excalidraw.py):
um `.excalidraw` é JSON com uma lista de retângulos, textos, linhas e elipses, então dá para escrever
o desenho inteiro por código, ícone incluído.

## Depois de gerar

1. abra o `.excalidraw` em [excalidraw.com](https://excalidraw.com) (menu **Abrir**, ou arraste o
   arquivo para a tela);
2. ajuste o que quiser: cada caixa é um grupo, então arrastar move retângulo, ícone e textos juntos;
3. **Exportar imagem...**, marque **Fundo**, escolha **Escala 2×** e salve o PNG nesta pasta.

As setas estão presas às caixas por `startBinding` e `endBinding`, então elas acompanham quando você
move alguma coisa.

**As setas desviam sozinhas.** Seta em diagonal entre colunas distantes passa por cima do que estiver
no meio, e isso ninguém vê no editor mas todo mundo vê no post. O gerador testa os corredores (os
vãos entre as colunas), escolhe o primeiro que não encosta em caixa nenhuma e, quando a coluna está
ocupada, contorna pela lateral. Conferido por script a cada geração: **nenhuma das 29 setas dos dois
diagramas atravessa uma caixa.**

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

**Não verificado:** a sintaxe dos `.mmd` não foi renderizada localmente (o `mmdc` pede Chromium).
Ela segue os mesmos construtos dos arquivos que já funcionaram no outro projeto, e o primeiro render
do GitHub confirma. Os `.excalidraw`, esses foram conferidos: ids únicos, nenhuma ligação apontando
para elemento inexistente, nenhuma caixa sobreposta, e uma prévia em PNG desenhada fora do Excalidraw
para olhar o layout.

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
